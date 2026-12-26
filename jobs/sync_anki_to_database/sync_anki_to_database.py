#!/usr/bin/env python3
"""Sync selected Anki note models into the app_suite database tables."""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "jobs"))
from job_interface import get_effective_job_config, load_job_config

PYTHON_TOOLS = ROOT / "jobs" / "app-tools" / "python"
sys.path.insert(0, str(PYTHON_TOOLS))
from anki_client import AnkiConnector  # noqa: E402

MODELS = (
    ("AIKanjiWithImage", "anki_kanji", "Kanji"),
    ("AIWordWithImage", "anki_word", "Word"),
)
META_COLUMNS = {
    "noteId": "anki_note_id",
    "guid": "anki_guid",
    "mod": "anki_modified_at",
    "usn": "anki_usn",
}


def load_dotenv() -> None:
    for path in (ROOT / ".env", ROOT / ".env.local"):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                value = value.strip()
                if value[:1] in {"'", '"'} and value[-1:] == value[:1]:
                    value = value[1:-1]
                os.environ.setdefault(key.strip(), value)


def database_connection() -> psycopg.Connection:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is required.")
    parsed = urlsplit(url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    url_schema = query.pop("schema", "public")
    schema = os.environ.get("BATCH_JOB_DB_SCHEMA", "").strip() or url_schema
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$-]{0,62}", schema):
        raise ValueError("Database schema name is invalid.")
    dsn = urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )
    return psycopg.connect(dsn, options=f'-c search_path="{schema}",public')


def field_value(field: Any) -> str | None:
    if isinstance(field, dict):
        value = field.get("value")
        return value if isinstance(value, str) else None
    return field if isinstance(field, str) else None


def normalize_note(note: dict[str, Any]) -> dict[str, Any]:
    fields = note.get("fields") or {}
    row: dict[str, Any] = {}
    for name, field in fields.items():
        value = field_value(field)
        if value is not None:
            row[name] = value
    row.update({column: note.get(source) for source, column in META_COLUMNS.items()})
    row["tags_json"] = note.get("tags") or []
    return row


def fetch_model_notes(anki: AnkiConnector, model: str) -> list[dict[str, Any]]:
    ids = anki._invoke("findNotes", {"query": f"note:{model}"})
    notes = []
    for start in range(0, len(ids), 200):
        notes.extend(anki._invoke("notesInfo", {"notes": ids[start : start + 200]}))
    return notes


def sync_table(
    db: psycopg.Connection,
    table: str,
    identity_column: str,
    notes: list[dict[str, Any]],
) -> tuple[int, int, int]:
    table_ident = sql.Identifier(table)
    columns = {
        row[0]
        for row in db.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema = current_schema() AND table_name = %s""",
            (table,),
        )
    }
    if not columns or identity_column not in columns:
        raise RuntimeError(f"Required table or column missing: {table}.{identity_column}")

    identities = [
        (field_value((note.get("fields") or {}).get(identity_column)) or "").strip()
        for note in notes
    ]
    counts = Counter(identity for identity in identities if identity)
    duplicate_identities = {identity for identity, count in counts.items() if count > 1}
    inserted = updated = skipped = 0

    with db.transaction():
        for note, identity in zip(notes, identities):
            if not identity or identity in duplicate_identities:
                skipped += 1
                continue
            row = normalize_note(note)
            row = {key: value for key, value in row.items() if key in columns}
            row[identity_column] = identity

            existing = None
            if row.get("anki_note_id") is not None:
                existing = db.execute(
                    sql.SQL("SELECT * FROM {} WHERE anki_note_id = %s LIMIT 1").format(
                        table_ident
                    ),
                    (row["anki_note_id"],),
                ).fetchone()
            if existing is None:
                existing = db.execute(
                    sql.SQL("SELECT * FROM {} WHERE {} = %s LIMIT 1").format(
                        table_ident, sql.Identifier(identity_column)
                    ),
                    (identity,),
                ).fetchone()

            if existing:
                cursor = db.execute(
                    sql.SQL("SELECT * FROM {} WHERE id = %s").format(table_ident),
                    (existing[0],),
                )
                existing_values = dict(zip((column.name for column in cursor.description), existing))
                assignments = [
                    sql.SQL("{} = %s").format(sql.Identifier(name))
                    for name in row
                    if name not in {"created_at", "updated_at", "sync_status", "upload_status"}
                    and existing_values.get(name) != row[name]
                ]
                values = [
                    Jsonb(value) if name == "tags_json" else value
                    for name, value in row.items()
                    if name not in {"created_at", "updated_at", "sync_status", "upload_status"}
                    and existing_values.get(name) != value
                ]
                if assignments:
                    db.execute(
                        sql.SQL("UPDATE {} SET {}, updated_at = NOW() WHERE id = %s").format(
                            table_ident, sql.SQL(", ").join(assignments)
                        ),
                        (*values, existing[0]),
                    )
                    updated += 1
            else:
                names = list(row)
                db.execute(
                    sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                        table_ident,
                        sql.SQL(", ").join(map(sql.Identifier, names)),
                        sql.SQL(", ").join(sql.Placeholder() for _ in names),
                    ),
                    tuple(
                        Jsonb(row[name]) if name == "tags_json" else row[name]
                        for name in names
                    ),
                )
                inserted += 1
    return inserted, updated, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usage", action="help", help="Show usage and exit.")
    parser.add_argument("--config", help="Common tools JSON config")
    args = parser.parse_args()
    load_dotenv()

    config = get_effective_job_config(load_job_config(__file__, args.config), "sync_anki_to_database")
    anki = AnkiConnector(config.get("anki", {}).get("api_url", "http://127.0.0.1:8765"))
    print("status=syncing progress=5")
    anki.sync()
    totals = [0, 0, 0]
    with database_connection() as db:
        for index, (model, table, identity) in enumerate(MODELS, start=1):
            notes = fetch_model_notes(anki, model)
            counts = sync_table(db, table, identity, notes)
            totals = [left + right for left, right in zip(totals, counts)]
            print(
                f"status={model} progress={5 + index * 45} "
                f"notes={len(notes)} inserted={counts[0]} "
                f"updated={counts[1]} skipped={counts[2]}"
            )
    print(
        f"status=completed progress=100 inserted={totals[0]} "
        f"updated={totals[1]} skipped={totals[2]}"
    )


if __name__ == "__main__":
    main()
