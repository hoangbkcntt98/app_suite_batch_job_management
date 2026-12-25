#!/usr/bin/env python3
"""Publish generated grammar lesson videos to a Facebook Page."""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
APP_TOOLS_ROOT = REPOSITORY_ROOT / "jobs" / "app-tools"
JOBS_ROOT = Path(__file__).resolve().parent
JOB_ID = "upload_grammar_videos_to_facebook"
if str(APP_TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_TOOLS_ROOT))
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from job_interface import get_effective_job_config, get_job_setting, job_settings
from python.ai import call_api
from python.config import load_config
from python.database import DatabasePool
from python.facebook import FacebookTool
from python.logger import get_logger


def _facebook_video_url(page_id: str | None, video_id: str) -> str | None:
    """Return a stable Page-video URL when Facebook only returns a video ID."""
    if not page_id or not video_id:
        return None
    return f"https://www.facebook.com/{page_id}/videos/{video_id}/"


def _chat_text(response: Any) -> str:
    if not isinstance(response, Mapping):
        raise RuntimeError("Caption AI response must be a JSON object.")
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], Mapping):
        raise RuntimeError("Caption AI response has no choices.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, Mapping) else None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Caption AI response has no text content.")
    caption = content.strip()
    if caption.startswith("```"):
        caption = re.sub(r"^```(?:text|markdown)?\s*|\s*```$", "", caption).strip()
    return caption


def _fallback_caption(row: Mapping[str, Any]) -> str:
    pattern = str(row.get("pattern") or "").strip()
    meaning = str(row.get("meaning_ja") or row.get("meaning_vi") or "").strip()
    structure = str(row.get("structure") or "").strip()
    usage = str(row.get("usage_note") or "").strip()
    details = [value for value in (meaning, structure, usage) if value]
    lesson_point = "\n".join(f"- {value}" for value in details[:2])
    lesson_details = f"\n{lesson_point}" if lesson_point else ""
    return (
        f"「{pattern}」、なんとなくで使っていませんか？\n\n"
        "この動画では、意味・使い方・ニュアンスを短時間で整理します。"
        f"{lesson_details}\n\n"
        "試験前の復習用に保存して、あなたならどんな例文を作るかコメントで教えてください。\n\n"
        "#JLPTN1 #N1文法 #日本語学習 #日本語文法 #JapaneseLearning"
    )


class GrammarFacebookUploadJob:
    def __init__(self, raw_config: dict[str, Any], *, schema: str | None = None) -> None:
        configured_schema = schema or get_job_setting(
            raw_config, JOB_ID, "database", "schema", None
        )
        if not configured_schema:
            configured_schema = get_job_setting(
                raw_config, "create_grammar_video_jobs", "database", "schema", "openclaw"
            )
        self.schema = str(configured_schema)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$-]*", self.schema):
            raise ValueError(f"Invalid PostgreSQL schema name: {self.schema!r}")
        self.schema_prefix = f'"{self.schema}"'
        self.settings = job_settings(raw_config, JOB_ID)
        self.config = get_effective_job_config(raw_config, JOB_ID)
        database_config = self.config.get("database", {})
        database_config = dict(database_config) if isinstance(database_config, Mapping) else {}
        current_options = str(database_config.get("options", "")).strip()
        database_config["options"] = (
            f'{current_options} -c search_path="{self.schema}",public'.strip()
        )
        self.config["database"] = database_config
        self.logger = get_logger("grammar-facebook-upload-job", self.config)
        self.database = DatabasePool.create(self.config)
        self.ensure_columns()

    def ensure_columns(self) -> None:
        self.database.execute(
            f"""ALTER TABLE {self.schema_prefix}."grammar_patterns"
                ADD COLUMN IF NOT EXISTS facebook_video_id TEXT,
                ADD COLUMN IF NOT EXISTS facebook_page_id TEXT,
                ADD COLUMN IF NOT EXISTS facebook_video_url TEXT,
                ADD COLUMN IF NOT EXISTS facebook_caption TEXT,
                ADD COLUMN IF NOT EXISTS facebook_published_at TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS facebook_upload_started_at TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS facebook_upload_status TEXT,
                ADD COLUMN IF NOT EXISTS facebook_error TEXT,
                ADD COLUMN IF NOT EXISTS facebook_response JSONB,
                ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ"""
        )

    def claim_next(self, *, retry_failed: bool) -> dict[str, Any] | None:
        rows = self.database.execute(
            f"""WITH candidate AS (
                    SELECT patterns.id
                    FROM {self.schema_prefix}."grammar_patterns" AS patterns
                    WHERE patterns.deleted_at IS NULL
                      AND NULLIF(BTRIM(patterns.video_path), '') IS NOT NULL
                      AND NULLIF(BTRIM(patterns.facebook_video_id), '') IS NULL
                      AND (
                        NULLIF(BTRIM(patterns.facebook_upload_status), '') IS NULL
                        OR (%s AND patterns.facebook_upload_status = 'failed')
                      )
                    ORDER BY patterns.id
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE {self.schema_prefix}."grammar_patterns" AS patterns
                SET facebook_upload_status = 'uploading',
                    facebook_upload_started_at = NOW(),
                    facebook_error = NULL,
                    updated_at = NOW()
                FROM candidate
                WHERE patterns.id = candidate.id
                RETURNING patterns.id AS pattern_id, patterns.pattern, patterns.video_path,
                          patterns.meaning_vi, patterns.meaning_ja, patterns.structure,
                          patterns.usage_note, patterns.nuance, patterns.signal,
                          patterns.after_clause""",
            (retry_failed,),
        )
        if not rows:
            return None
        row = rows[0]
        if not isinstance(row, dict):
            raise RuntimeError("Database claim returned an invalid row.")
        return row

    def generate_caption(self, row: Mapping[str, Any]) -> tuple[str, str]:
        chat = self.config.get("ai", {}).get("chat", {})
        if not isinstance(chat, Mapping) or not str(chat.get("endpoint", "")).strip():
            self.logger.warning("ai.chat is not configured; using the built-in caption template.")
            return _fallback_caption(row), "template"
        model = str(chat.get("model", "")).strip()
        if not model:
            self.logger.warning("ai.chat.model is not configured; using the built-in caption template.")
            return _fallback_caption(row), "template"

        prompt = f"""Write one engaging Japanese Facebook caption for a short Japanese grammar lesson video.
The audience is Japanese learners preparing for JLPT. Start with a strong natural hook, state the
specific learning value, invite a comment or save, and end with 3 to 6 relevant hashtags. Keep it
friendly and trustworthy; do not exaggerate results, add URLs, use markdown headings, or mention AI.
Return only the Japanese caption. Keep it under 1,500 characters.

Grammar pattern: {row.get("pattern", "")}
Vietnamese meaning: {row.get("meaning_vi", "")}
Japanese meaning: {row.get("meaning_ja", "")}
Structure: {row.get("structure", "")}
Usage note: {row.get("usage_note", "")}
Nuance: {row.get("nuance", "")}
Signal: {row.get("signal", "")}
After clause: {row.get("after_clause", "")}"""
        try:
            response = call_api(
                str(chat["endpoint"]),
                service="chat",
                payload={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "Write concise Japanese social copy only.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": float(chat.get("caption_temperature", 0.8)),
                    "max_tokens": int(chat.get("caption_max_tokens", 500)),
                },
                config=self.config,
            )
            caption = _chat_text(response)
            if len(caption) > 1_500:
                caption = caption[:1_500].rstrip()
            return caption, "ai"
        except Exception as error:
            self.logger.warning(
                "Caption AI failed for grammar pattern_id=%s; using template: %s",
                row.get("pattern_id"),
                error,
            )
            return _fallback_caption(row), "template"

    def upload_options(self, row: Mapping[str, Any], caption: str) -> dict[str, Any]:
        configured = self.settings.get("facebook_upload", {})
        options = dict(configured) if isinstance(configured, Mapping) else {}
        allowed = {"page_id", "scheduled_publish_time", "extra_fields"}
        invalid = sorted(set(options) - allowed)
        if invalid:
            raise ValueError(
                "job_config.upload_grammar_videos_to_facebook.facebook_upload "
                f"only supports: {', '.join(sorted(allowed))}; got {', '.join(invalid)}."
            )
        options["title"] = str(row.get("pattern") or "").strip() or "JLPT N1 Grammar"
        options["description"] = caption
        return options

    def resolve_video_path(self, value: Any) -> str:
        """Resolve old database paths to the active media mount when configured."""
        source = str(value or "").strip()
        if not source:
            raise ValueError("grammar_patterns.video_path is empty.")
        if urlsplit(source).scheme in {"http", "https"}:
            return source

        source_path = Path(source).expanduser()
        if source_path.is_file():
            return str(source_path)
        mappings = self.settings.get("video_path_mappings", {})
        if not isinstance(mappings, Mapping):
            raise ValueError(
                "job_config.upload_grammar_videos_to_facebook.video_path_mappings "
                "must be an object."
            )
        for old_root, new_root in mappings.items():
            if not isinstance(old_root, str) or not isinstance(new_root, str):
                raise ValueError("video_path_mappings keys and values must be strings.")
            try:
                relative_path = source_path.relative_to(Path(old_root).expanduser())
            except ValueError:
                continue
            mapped_path = Path(new_root).expanduser() / relative_path
            if mapped_path.is_file():
                self.logger.info("Resolved legacy video path %s to %s.", source_path, mapped_path)
                return str(mapped_path)
        return source

    def mark_uploaded(
        self,
        row: Mapping[str, Any],
        *,
        caption: str,
        response: Mapping[str, Any],
        page_id: str | None,
    ) -> dict[str, Any]:
        video_id = str(response.get("id") or "").strip()
        if not video_id:
            raise RuntimeError("Facebook upload response omitted the video id.")
        video_url = str(
            response.get("permalink_url")
            or response.get("link")
            or _facebook_video_url(page_id, video_id)
            or ""
        ).strip() or None
        self.database.execute(
            f"""UPDATE {self.schema_prefix}."grammar_patterns"
                SET facebook_video_id = %s,
                    facebook_page_id = %s,
                    facebook_video_url = %s,
                    facebook_caption = %s,
                    facebook_published_at = NOW(),
                    published_at = NOW(),
                    facebook_upload_status = 'uploaded',
                    facebook_error = NULL,
                    facebook_response = %s::jsonb,
                    updated_at = NOW()
                WHERE id = %s""",
            (
                video_id,
                page_id,
                video_url,
                caption,
                json.dumps(dict(response), ensure_ascii=False),
                row["pattern_id"],
            ),
        )
        return {
            "pattern_id": row["pattern_id"],
            "facebook_video_id": video_id,
            "facebook_video_url": video_url,
        }

    def mark_failed(self, row: Mapping[str, Any], error: Exception) -> None:
        self.database.execute(
            f"""UPDATE {self.schema_prefix}."grammar_patterns"
                SET facebook_upload_status = 'failed',
                    facebook_error = %s,
                    updated_at = NOW()
                WHERE id = %s AND NULLIF(BTRIM(facebook_video_id), '') IS NULL""",
            (str(error)[:4000], row["pattern_id"]),
        )

    def run(self, *, limit: int, retry_failed: bool) -> dict[str, Any]:
        uploaded: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        facebook = FacebookTool(config=self.config)
        facebook_config = self.config.get("facebook", {})
        default_page_id = (
            str(facebook_config.get("page_id") or "").strip()
            if isinstance(facebook_config, Mapping)
            else ""
        )

        for _ in range(limit):
            row = self.claim_next(retry_failed=retry_failed)
            if row is None:
                break
            try:
                caption, caption_source = self.generate_caption(row)
                options = self.upload_options(row, caption)
                page_id = str(options.get("page_id") or default_page_id).strip() or None
                self.logger.info(
                    "Uploading grammar pattern_id=%s to Facebook (caption=%s).",
                    row["pattern_id"],
                    caption_source,
                )
                video_path = self.resolve_video_path(row["video_path"])
                response = facebook.upload_video(video_path, **options)
                try:
                    uploaded.append(
                        self.mark_uploaded(
                            row,
                            caption=caption,
                            response=response,
                            page_id=page_id,
                        )
                    )
                except Exception as error:
                    # Facebook may have accepted the upload even if saving its ID fails.
                    # Leave the row as uploading so a later batch cannot post it again.
                    self.logger.exception(
                        "Facebook upload succeeded for grammar pattern_id=%s, "
                        "but its result could not be saved; leaving it as uploading.",
                        row["pattern_id"],
                    )
                    failures.append({"pattern_id": row["pattern_id"], "error": str(error)})
            except Exception as error:
                self.logger.exception(
                    "Facebook upload failed for grammar pattern_id=%s.", row["pattern_id"]
                )
                self.mark_failed(row, error)
                failures.append({"pattern_id": row["pattern_id"], "error": str(error)})

        return {
            "success": not failures,
            "limit": limit,
            "uploaded": uploaded,
            "failed": failures,
        }

    def close(self) -> None:
        self.database.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upload generated grammar videos to Facebook."
    )
    parser.add_argument("--usage", action="help", help="Show usage and exit.")
    parser.add_argument(
        "--config",
        help="Config JSON; defaults to COMMON_TOOLS_CONFIG or jobs/app-tools/config.json.",
    )
    parser.add_argument(
        "--schema",
        help=f"PostgreSQL schema; overrides job_config.{JOB_ID}.schema.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="Maximum number of grammar videos to upload (default: 1).",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Retry rows whose previous Facebook upload failed.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging.")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive.")

    job: GrammarFacebookUploadJob | None = None
    try:
        config = load_config(args.config)
        job = GrammarFacebookUploadJob(config, schema=args.schema)
        if args.verbose:
            job.logger.setLevel(logging.DEBUG)
        result = job.run(limit=args.limit, retry_failed=args.retry_failed)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["success"] else 1
    except Exception as error:
        print(json.dumps({"success": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    finally:
        if job is not None:
            job.close()


if __name__ == "__main__":
    raise SystemExit(main())
