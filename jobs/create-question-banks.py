#!/usr/bin/env python3
"""Generate unreviewed Quiz Hub questions for existing topics and certifications.

The default per-topic cap is 1000; pass -limit 0 to disable it. No database or
schema is created: DATABASE_URL selects PostgreSQL, otherwise an explicit,
existing Quiz Hub SQLite path is required.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from job_interface import get_effective_job_config


ROOT = Path(__file__).resolve().parents[1]
QUIZ_ROOT = (ROOT.parent / "quiz-hub").resolve()
TABLE_NAMES = {
    "topics": ("quiz_hub_topics", "topics"),
    "levels": ("quiz_hub_topic_levels", "topic_levels"),
    "sections": ("quiz_hub_level_sections", "level_sections"),
    "questions": ("quiz_hub_questions", "questions"),
    "question_levels": ("quiz_hub_question_levels", "question_levels"),
    "question_sections": ("quiz_hub_question_sections", "question_sections"),
    "answers": ("quiz_hub_answers", "answers"),
}
BATCH_SIZE = 5


def progress(percent: int, stage: str) -> None:
    print(f"progress={percent} status={stage}", flush=True)


def key(text: str) -> str:
    return unicodedata.normalize("NFC", text.strip()).casefold()


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def nonnegative(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be a nonnegative integer")
    return number


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usage", action="help", help="Show usage and exit.")
    parser.add_argument("--config", help="Batch scheduler JSON configuration path")
    parser.add_argument("-n", type=positive, default=10, help="New questions per eligible topic/cert (default: 10)")
    parser.add_argument("-limit", type=nonnegative, default=1000,
                        help="Maximum total questions per topic across all certs (default: 1000; 0 = unlimited)")
    parser.add_argument("-topic", type=positive, help="Topic ID (default: all)")
    parser.add_argument("-cert", help="Certification/level ID or name (default: all)")
    parser.add_argument("-section", help="Section ID or name (default: all)")
    parser.add_argument("-ai_base_url", help="Override ai.chat.base_url")
    parser.add_argument("-ai_api_key", help="Override ai.chat.api_key (avoid CLI secrets in shared process lists)")
    return parser.parse_args(argv)


def load_config(path: str | None) -> dict:
    if path is None:
        path = str(ROOT / "jobs/app-tools/config.json")
    with open(path, encoding="utf-8") as stream:
        config = json.load(stream)
    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object")
    return get_effective_job_config(config, "create-question-banks")


def tables_for(schema: str | None) -> dict[str, str]:
    if schema is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,62}", schema):
        raise ValueError("Invalid Quiz Hub PostgreSQL schema")
    return {name: (f'"{schema}".{pair[0]}' if schema is not None else pair[1])
            for name, pair in TABLE_NAMES.items()}


def connect_database(config: dict):
    url = os.environ.get("DATABASE_URL", "").strip()
    settings = config.get("quiz_hub", {})
    if not isinstance(settings, dict):
        raise ValueError("quiz_hub config must be an object")
    if url:
        parsed = urlsplit(url)
        if parsed.scheme not in ("postgres", "postgresql"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        database = config.get("database", {})
        if not isinstance(database, dict):
            database = {}
        schema = query.pop("schema", None) or settings.get("schema") or database.get("schema") or "public"
        names = tables_for(schema)
        # The schema query parameter is for Quiz Hub, not a libpq connection option.
        dsn = urlunsplit(parsed._replace(query=urlencode(query)))
        import psycopg  # Optional when using SQLite.
        # Read/planning queries must not leave an implicit transaction open
        # before insert_batch acquires its per-topic lock.
        return psycopg.connect(dsn, autocommit=True), names, True

    path = os.environ.get("QUIZ_HUB_DB_PATH") or settings.get("sqlite_path") or settings.get("db_path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("Set DATABASE_URL or an explicit quiz_hub.sqlite_path for an existing SQLite database")
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = QUIZ_ROOT / target
    target = target.resolve()
    if QUIZ_ROOT not in target.parents or target.suffix not in (".sqlite", ".sqlite3", ".db") or not target.is_file():
        raise ValueError("SQLite path must be an existing Quiz Hub database under quiz-hub")
    # mode=rw prevents SQLite from silently creating an empty database.
    from urllib.parse import quote
    connection = sqlite3.connect(f"file:{quote(str(target))}?mode=rw", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection, tables_for(None), False


def run_sql(db, postgres: bool, sql: str, args: tuple = ()):
    if postgres:
        # Only internally constructed SQL uses '?' bind markers.
        sql = sql.replace("?", "%s")
    return db.execute(sql, args)


def rows(db, pg: bool, sql: str, args: tuple = ()) -> list[dict]:
    cursor = run_sql(db, pg, sql, args)
    if pg:
        return [dict(zip((col.name for col in cursor.description), row)) for row in cursor.fetchall()]
    return [dict(row) for row in cursor.fetchall()]


def begin(db, pg: bool) -> None:
    if pg:
        run_sql(db, pg, "BEGIN")
    else:
        run_sql(db, pg, "BEGIN IMMEDIATE")


def matches(value: str | None, row: dict) -> bool:
    if value is None:
        return True
    if value.isdecimal() and int(value) == row["id"]:
        return True
    return key(value) == key(row["name"])


def allocate(sections: list[dict], count: int) -> list[tuple[dict, int]]:
    """Balance final section totals against relative weights, including existing counts."""
    if not sections:
        return []
    weights = [max(0.0, float(s["percentage"] or 0)) for s in sections]
    if not any(weights):
        weights = [1.0] * len(sections)
    assigned = [0] * len(sections)
    total = sum(s["existing"] for s in sections) + count
    for _ in range(count):
        choice = max(
            (i for i, weight in enumerate(weights) if weight > 0),
            key=lambda i: (total * weights[i] / sum(weights) - sections[i]["existing"] - assigned[i],
                           -assigned[i], -i),
        )
        assigned[choice] += 1
    return [(section, amount) for section, amount in zip(sections, assigned) if amount]


def validate_response(body: str, expected: int) -> list[dict]:
    try:
        data = json.loads(body)
    except (TypeError, ValueError) as exc:
        raise ValueError("AI returned invalid JSON") from exc
    if not isinstance(data, dict) or set(data) != {"questions"} or not isinstance(data["questions"], list):
        raise ValueError("AI must return a JSON object with a questions array")
    if len(data["questions"]) != expected:
        raise ValueError("AI returned the wrong number of questions")
    seen = set()
    result = []
    for item in data["questions"]:
        if not isinstance(item, dict) or set(item) != {"question", "type", "answers"}:
            raise ValueError("AI question has invalid fields")
        question = item["question"]
        answers = item["answers"]
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
            raise ValueError("AI question text is invalid")
        if item["type"] not in ("single", "multiple") or not isinstance(answers, list) or not 2 <= len(answers) <= 10:
            raise ValueError("AI question type or answer count is invalid")
        question = question.strip()
        if key(question) in seen:
            raise ValueError("AI response contains duplicate questions")
        seen.add(key(question))
        clean = []
        options = set()
        for answer in answers:
            if not isinstance(answer, dict) or set(answer) - {"text", "correct", "note"} or not {"text", "correct"} <= set(answer):
                raise ValueError("AI answer has invalid fields")
            text = answer["text"]
            note = answer.get("note")
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1000 or type(answer["correct"]) is not bool:
                raise ValueError("AI answer text or correctness is invalid")
            if note is not None and (not isinstance(note, str) or len(note.strip()) > 2000):
                raise ValueError("AI answer note is invalid")
            if key(text) in options:
                raise ValueError("AI answer options must be unique")
            options.add(key(text))
            clean.append({"text": text.strip(), "correct": answer["correct"], "note": note.strip() if note else None})
        correct = sum(answer["correct"] for answer in clean)
        if (item["type"] == "single" and correct != 1) or (item["type"] == "multiple" and correct < 2):
            raise ValueError("AI answer key does not match question type")
        result.append({"question": question, "type": item["type"], "answers": clean})
    return result


def ai_settings(config: dict, args: argparse.Namespace) -> tuple[str, str, str, str, int]:
    ai = config.get("ai", {})
    chat = ai.get("chat", {}) if isinstance(ai, dict) else {}
    if not isinstance(chat, dict):
        raise ValueError("ai.chat config must be an object")
    base = args.ai_base_url or chat.get("base_url")
    endpoint = chat.get("endpoint", "/chat/completions")
    model = chat.get("model")
    env_name = chat.get("api_key_env")
    if env_name is not None and (not isinstance(env_name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env_name)):
        raise ValueError("Invalid ai.chat.api_key_env")
    api_key = args.ai_api_key or (os.environ.get(env_name) if env_name else None) or chat.get("api_key")
    if not all(isinstance(s, str) and s.strip() for s in (base, endpoint, model, api_key)):
        raise ValueError("Configure ai.chat base_url, endpoint, model and api_key/api_key_env")
    if not isinstance(endpoint, str) or not endpoint.startswith("/") or endpoint.startswith("//"):
        raise ValueError("ai.chat.endpoint must be a relative path")
    parsed = urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Invalid ai.chat.base_url")
    timeout = chat.get("timeout_seconds", 120)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 300:
        raise ValueError("Invalid ai.chat.timeout_seconds")
    return base.rstrip("/") + endpoint, model, api_key, chat.get("api_key_header", "Authorization"), int(timeout)


def generate(settings: tuple, topic: dict, level: dict, section: dict | None, count: int) -> list[dict]:
    url, model, api_key, header, timeout = settings
    if header not in ("Authorization", "X-API-Key"):
        raise ValueError("Only Authorization and X-API-Key AI auth headers are supported")
    payload = {
        "model": model,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": (
                "Create original, accurate quiz questions. Return ONLY JSON: "
                '{"questions":[{"question":"...", "type":"single|multiple",'
                '"answers":[{"text":"...", "correct":true, "note":"optional"}]}]}. '
                "Each question needs 2-10 distinct options; single requires exactly one "
                "correct answer, multiple requires at least two. No markdown."
            )},
            {"role": "user", "content": (
                f"Generate exactly {count} different questions for topic {topic['name']!r}, "
                f"certification/level {level['name']!r}"
                + (f", section {section['name']!r}" if section else " (no sections defined)")
                + "."
            )},
        ],
    }
    from urllib.error import HTTPError, URLError
    request = Request(url, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json",
                               header: f"Bearer {api_key}" if header == "Authorization" else api_key})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_001)
    except (HTTPError, URLError) as exc:
        raise RuntimeError("AI request failed (response details withheld)") from exc
    if len(raw) > 2_000_000:
        raise ValueError("AI response is too large")
    try:
        response = json.loads(raw)
        content = response["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("AI chat response has invalid structure") from exc
    return validate_response(content, count)


def insert_batch(db, pg: bool, tables: dict, topic: dict, level: dict,
                 section: dict | None, questions: list[dict], limit: int) -> tuple[int, int]:
    """Serialize cooperating writers per topic; recheck cap and duplicates under the lock."""
    begin(db, pg)
    try:
        if pg:
            run_sql(db, pg, "SELECT pg_advisory_xact_lock(?, ?)", (107019, topic["id"]))
        # SQLite BEGIN IMMEDIATE serializes writers, including other instances of this job.
        t = tables
        if not rows(db, pg, f"SELECT id FROM {t['levels']} WHERE id = ? AND topic_id = ?", (level["id"], topic["id"])):
            raise ValueError("Selected level was removed during generation")
        if section and not rows(db, pg, f"SELECT id FROM {t['sections']} WHERE id = ? AND level_id = ? AND topic_id = ?",
                                (section["id"], level["id"], topic["id"])):
            raise ValueError("Selected section was removed during generation")
        count = rows(db, pg, f"SELECT COUNT(*) AS n FROM {t['questions']} WHERE topic_id = ?", (topic["id"],))[0]["n"]
        existing = rows(db, pg, f"SELECT q.question FROM {t['questions']} q "
                        f"JOIN {t['question_levels']} ql ON ql.question_id = q.id "
                        "WHERE q.topic_id = ? AND ql.level_id = ?", (topic["id"], level["id"]))
        seen = {key(row["question"]) for row in existing}
        inserted = 0
        skipped = 0
        for item in questions:
            if key(item["question"]) in seen or (limit and count + inserted >= limit):
                skipped += 1
                continue
            seen.add(key(item["question"]))
            if pg:
                cursor = run_sql(db, pg, f"INSERT INTO {t['questions']} (topic_id, question, type, reviewed) "
                                 "VALUES (?, ?, ?, 0) RETURNING id", (topic["id"], item["question"], item["type"]))
                question_id = cursor.fetchone()[0]
            else:
                cursor = run_sql(db, pg, f"INSERT INTO {t['questions']} (topic_id, question, type, reviewed) "
                                 "VALUES (?, ?, ?, 0)", (topic["id"], item["question"], item["type"]))
                question_id = cursor.lastrowid
            run_sql(db, pg, f"INSERT INTO {t['question_levels']} (question_id, topic_id, level_id) VALUES (?, ?, ?)",
                    (question_id, topic["id"], level["id"]))
            if section:
                run_sql(db, pg, f"INSERT INTO {t['question_sections']} "
                        "(question_id, section_id, topic_id, level_id) VALUES (?, ?, ?, ?)",
                        (question_id, section["id"], topic["id"], level["id"]))
            for position, answer in enumerate(item["answers"], 1):
                run_sql(db, pg, f"INSERT INTO {t['answers']} (question_id, position, text, correct, note) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (question_id, position, answer["text"], int(answer["correct"]), answer["note"]))
            inserted += 1
        if pg:
            run_sql(db, pg, "COMMIT")
        else:
            db.commit()
        return inserted, skipped
    except Exception:
        if pg:
            run_sql(db, pg, "ROLLBACK")
        else:
            db.rollback()
        raise


def run(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    db, tables, pg = connect_database(config)
    try:
        t = tables
        # Fail before calling AI if the selected database is not a Quiz Hub database.
        topics = rows(db, pg, f"SELECT id, name FROM {t['topics']} ORDER BY id")
        if args.topic is not None:
            topics = [topic for topic in topics if topic["id"] == args.topic]
            if not topics:
                raise ValueError("Topic ID not found")
        levels = rows(db, pg, f"SELECT id, topic_id, name FROM {t['levels']} ORDER BY id")
        sections = rows(db, pg, f"SELECT id, topic_id, level_id, name, percentage FROM {t['sections']} ORDER BY id")
        if args.cert and not any(matches(args.cert, level) for level in levels if level["topic_id"] in {t["id"] for t in topics}):
            raise ValueError("Certification/level not found")
        if args.section and not any(matches(args.section, section) for section in sections
                                    if section["topic_id"] in {t["id"] for t in topics}):
            raise ValueError("Section not found")
        work = [(topic, level) for topic in topics for level in levels
                if level["topic_id"] == topic["id"] and matches(args.cert, level)]
        for topic in topics:
            if not any(level["topic_id"] == topic["id"] for level in levels):
                print(f"Topic {topic['id']}: no level/certification; skipped", flush=True)
        if not work:
            progress(100, "done")
            print("No eligible topic/certification pairs", flush=True)
            return
        settings = None
        total_inserted = total_skipped = 0
        for index, (topic, level) in enumerate(work):
            level_sections = [s for s in sections if s["topic_id"] == topic["id"] and s["level_id"] == level["id"]]
            if args.section:
                level_sections = [s for s in level_sections if matches(args.section, s)]
                if not level_sections:
                    print(f"Topic {topic['id']} level {level['id']}: no matching section; skipped", flush=True)
                    continue
            topic_count = rows(db, pg, f"SELECT COUNT(*) AS n FROM {t['questions']} WHERE topic_id = ?", (topic["id"],))[0]["n"]
            allowance = args.n if not args.limit else min(args.n, max(0, args.limit - topic_count))
            progress(1 + 97 * index // len(work), "planning")
            if not allowance:
                print(f"Topic {topic['id']}: cap reached; skipped", flush=True)
                continue
            for section in level_sections:
                section["existing"] = rows(db, pg, f"SELECT COUNT(*) AS n FROM {t['question_sections']} "
                                           "WHERE section_id = ? AND topic_id = ? AND level_id = ?",
                                           (section["id"], topic["id"], level["id"]))[0]["n"]
            assignments = allocate(level_sections, allowance) if level_sections else [(None, allowance)]
            if settings is None:
                settings = ai_settings(config, args)
            for section, amount in assignments:
                for offset in range(0, amount, BATCH_SIZE):
                    size = min(BATCH_SIZE, amount - offset)
                    progress(1 + 97 * index // len(work), "generating")
                    questions = generate(settings, topic, level, section, size)
                    progress(1 + 97 * index // len(work), "saving")
                    inserted, skipped = insert_batch(db, pg, t, topic, level, section, questions, args.limit)
                    total_inserted += inserted
                    total_skipped += skipped
                    print(f"Topic {topic['id']} level {level['id']} section "
                          f"{section['id'] if section else 'none'}: inserted={inserted} skipped={skipped}", flush=True)
        progress(100, "done")
        print(f"Complete: inserted={total_inserted} skipped={total_skipped}", flush=True)
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        run(args)
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        # Never print exception strings: drivers and HTTP errors may include credentials.
        progress(100, "failed")
        print(f"Question bank job failed ({type(exc).__name__}); check configuration or AI response", file=sys.stderr)
        return 1
    except Exception:
        progress(100, "failed")
        print("Question bank job failed; database or AI error", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
