#!/usr/bin/env python3
"""Run the WordCreator job once for every distinct Kanji source in Anki."""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "jobs" / "app-tools"
JOBS = ROOT / "jobs"
WORD_CREATOR_JOB = JOBS / "create_word_creator_jobs"
JOB_ID = "create_all_word_creator_jobs"
CHILD_JOB_ID = "create_word_creator_jobs"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(JOBS))
sys.path.insert(0, str(WORD_CREATOR_JOB))

from create_word_creator_jobs import _db_options, _quoted_identifier, _url_settings
from job_interface import get_effective_job_config, get_job_setting, job_settings, load_job_config

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError as error:
    raise RuntimeError("Install jobs/app-tools/python/requirements.txt first.") from error


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate WordCreator videos for every Kanji source in Anki."
    )
    parser.add_argument("--usage", action="help", help="Show usage and exit.")
    parser.add_argument("--config", default=None, help="Job config JSON (default: sibling config.json).")
    parser.add_argument("--duration", type=float, help="Override video duration.")
    parser.add_argument("--fps", type=int, help="Override video FPS.")
    parser.add_argument("--limit", type=int, help="Maximum number of Kanji sources to process.")
    parser.add_argument(
        "--fixed-fps",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Override fixed_fps from config; use --no-fixed-fps for automatic FPS.",
    )
    parser.add_argument("--step", type=int, help="Maximum concurrent Kanji source tasks.")
    parser.add_argument(
        "--schema",
        "--anki-schema",
        dest="anki_schema",
        help="Schema containing anki_kanji and anki_videos; overrides config.",
    )
    args = parser.parse_args(argv)
    return args


def resolve_options(args: argparse.Namespace, config: dict[str, Any]) -> dict[str, Any]:
    """Resolve CLI first, then create_all_word_creator_jobs config, then defaults."""
    settings = job_settings(config, JOB_ID)
    try:
        duration = float(args.duration if args.duration is not None else settings.get("duration", 10))
        fps = int(args.fps if args.fps is not None else settings.get("fps", 25))
        step = int(args.step if args.step is not None else settings.get("step", 1))
        raw_limit = args.limit if args.limit is not None else settings.get("limit")
        limit = int(raw_limit) if raw_limit is not None else None
    except (TypeError, ValueError) as error:
        raise ValueError("duration, fps, step, and limit must be numeric.") from error
    fixed_fps = args.fixed_fps if args.fixed_fps is not None else settings.get("fixed_fps", False)
    if not isinstance(fixed_fps, bool):
        raise ValueError("fixed_fps must be a JSON boolean.")
    if not 0 < duration <= 300:
        raise ValueError("duration must be greater than 0 and at most 300.")
    if not 1 <= fps <= 60:
        raise ValueError("fps must be from 1 to 60.")
    if step < 1:
        raise ValueError("step must be a positive integer.")
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer.")

    child_schema = get_job_setting(config, CHILD_JOB_ID, "database", "schema", "public")
    configured_schema = get_job_setting(
        config,
        JOB_ID,
        "database",
        "schema",
        get_job_setting(config, CHILD_JOB_ID, "job_config", "anki_schema", child_schema),
    )
    schema = str(args.anki_schema or configured_schema)
    _quoted_identifier(schema)
    return {
        "duration": duration,
        "fps": fps,
        "fixed_fps": fixed_fps,
        "step": step,
        "limit": limit,
        "anki_schema": schema,
    }


def get_anki_sources(config: dict[str, Any], schema: str) -> list[str]:
    effective = get_effective_job_config(config, CHILD_JOB_ID)
    schema_sql = _quoted_identifier(schema)
    main_db = dict(effective.get("database", {}))
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        main_db.update(_url_settings(database_url))
    if not main_db:
        raise ValueError("Configure database in app-tools config or set DATABASE_URL.")

    anki_db = dict(effective.get("anki_database", {}))
    anki_url = os.environ.get("VIDEO_ANKI_DATABASE_URL", "").strip()
    if anki_url:
        anki_db.update(_url_settings(anki_url))
    if not anki_db:
        anki_db = main_db

    with psycopg.connect(**_db_options(anki_db), row_factory=dict_row) as database:
        rows = database.execute(
            f"""SELECT DISTINCT BTRIM(k."Kanji") AS source
               FROM {schema_sql}.anki_kanji k
               WHERE NULLIF(BTRIM(k."Kanji"), '') IS NOT NULL
                 AND NULLIF(BTRIM(k."RequiredVocabulary"), '') IS NOT NULL
                 AND k.anki_note_id IS NOT NULL
                 AND NOT EXISTS (
                   SELECT 1
                   FROM {schema_sql}.anki_videos v
                   WHERE v.anki_note_id = k.anki_note_id
                     AND NULLIF(BTRIM(v.video_path), '') IS NOT NULL
                 )
               ORDER BY source"""
        ).fetchall()
    return [str(row["source"]) for row in rows]


def build_child_command(config_path: str, source: str, options: dict[str, Any]) -> list[str]:
    command = [
        sys.executable,
        str(WORD_CREATOR_JOB / "create_word_creator_jobs.py"),
        "--config",
        config_path,
        "--source",
        source,
        "--duration",
        str(options["duration"]),
        "--fps",
        str(options["fps"]),
        "--anki-schema",
        options["anki_schema"],
    ]
    if options["fixed_fps"]:
        command.append("--fixed-fps")
    return command


def run() -> int:
    args = parse_args()
    config = load_job_config(__file__, args.config)
    try:
        options = resolve_options(args, config)
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    sources = get_anki_sources(config, options["anki_schema"])
    if options["limit"] is not None:
        sources = sources[: options["limit"]]
    if not sources:
        print("status=no_sources progress=0%", flush=True)
        return 0

    failed_sources: list[str] = []
    total = len(sources)
    print(f"Found {total} distinct Kanji sources.", flush=True)

    def run_source(source: str) -> tuple[str, int, str]:
        command = build_child_command(config["_config_path"], source, options)
        process = subprocess.run(
            command,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return source, process.returncode, process.stdout

    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=options["step"]) as executor:
        futures = [executor.submit(run_source, source) for source in sources]
        for future in concurrent.futures.as_completed(futures):
            source, exit_code, output = future.result()
            completed += 1
            print(f"Finished Kanji source task: {source}", flush=True)
            if output:
                print(output, end="" if output.endswith("\n") else "\n", flush=True)
            if exit_code:
                failed_sources.append(source)
                print(f"Kanji source failed: {source} (exit={exit_code})", flush=True)
            print(
                f"Progress {completed}/{total} ({int(completed * 100 / total)}%) "
                f"status=kanji_{completed}_of_{total}",
                flush=True,
            )

    if failed_sources:
        print(
            f"Failed {len(failed_sources)}/{total} sources: "
            + ", ".join(failed_sources),
            flush=True,
        )
        return 1
    print(f"All {total} Kanji sources completed.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
