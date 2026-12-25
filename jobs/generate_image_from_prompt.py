#!/usr/bin/env python3
"""Generate images from prompt rows, upload them, then store each image URL."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, quote, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
JOBS_ROOT = ROOT / "jobs"
TOOLS_ROOT = JOBS_ROOT / "app-tools"
JOB_ID = "generate_image_from_prompt"

if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))
if str(JOBS_ROOT) not in sys.path:
    sys.path.insert(0, str(JOBS_ROOT))

from job_interface import get_effective_job_config
from python.ai import text_to_image
from python.config import load_config
from python.google import upload_drive_file
from python.logger import get_logger

IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_$-]{0,62}")
DATABASE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_$-]{0,62}")


def progress(percent: int, stage: str) -> None:
    print(f"progress={max(0, min(100, percent))} status={stage}", flush=True)


def identifier(value: str) -> str:
    if not IDENTIFIER_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("must be a valid PostgreSQL identifier")
    return value


def database_name(value: str) -> str:
    if not DATABASE_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("must be a valid PostgreSQL database name")
    return value


def quote_identifier(value: str, label: str) -> str:
    if not IDENTIFIER_RE.fullmatch(value):
        raise ValueError(f"Invalid {label}")
    return f'"{value}"'


class UsageAction(argparse.Action):
    """Print usage without requiring the normal job arguments."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | None,
        option_string: str | None = None,
    ) -> None:
        parser.print_help()
        parser.exit()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--usage",
        nargs=0,
        action=UsageAction,
        help="Show this usage information and exit",
    )
    parser.add_argument("--config", help="Optional app-tools JSON config path")
    parser.add_argument(
        "--schema",
        type=identifier,
        help="Optional PostgreSQL schema; defaults to config, DATABASE_URL, or public",
    )
    parser.add_argument(
        "--provider",
        choices=("google-drive", "oci"),
        default="oci",
        help="Upload provider (default: oci)",
    )
    parser.add_argument(
        "--oci-url",
        help="OCI bucket PAR URL; required when --provider oci",
    )
    parser.add_argument(
        "--drive-url",
        help="Google Drive folder ID or folder URL; required when --provider google-drive",
    )
    parser.add_argument(
        "--database",
        type=database_name,
        required=True,
        help="PostgreSQL database name to use",
    )
    parser.add_argument(
        "--table",
        type=identifier,
        required=True,
        help="Table containing the prompts and image URL column",
    )
    parser.add_argument(
        "--image-col",
        type=identifier,
        required=True,
        help="Column to receive the uploaded image URL",
    )
    parser.add_argument(
        "--prompt-col",
        type=identifier,
        required=True,
        help="Column containing the image-generation prompt",
    )
    parser.add_argument(
        "--remove-local",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Delete generated local images after upload; enabled by default",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.provider == "oci" and not args.oci_url:
        parser.error("--oci-url is required when --provider oci")
    if args.provider == "google-drive" and not args.drive_url:
        parser.error("--drive-url is required when --provider google-drive")
    return args


def database_connection(
    config: dict[str, Any],
    database: str,
    schema_override: str | None,
) -> tuple[Any, str]:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    database_settings = config.get("database", {})
    if not isinstance(database_settings, dict):
        database_settings = {}
    query: dict[str, str] = {}
    if database_url:
        parsed = urlsplit(database_url)
        if parsed.scheme not in ("postgres", "postgresql") or not parsed.netloc:
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    # schema is an application setting, not a libpq connection parameter.
    # Always remove it, even when --schema or config supplies the final value.
    url_schema = query.pop("schema", None)
    configured_schema = (
        schema_override or database_settings.get("schema") or url_schema or "public"
    )
    if not isinstance(configured_schema, str):
        raise ValueError("Database schema must be a string")

    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install jobs/app-tools/python/requirements.txt for PostgreSQL.") from exc

    if database_url:
        # DATABASE_URL supplies credentials and host; --database picks its database path.
        dsn = urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                f"/{quote(database, safe='')}",
                urlencode(query),
                parsed.fragment,
            )
        )
        return psycopg.connect(dsn, autocommit=True), quote_identifier(
            configured_schema, "schema"
        )

    connection_settings: dict[str, Any] = {"dbname": database}
    for key in ("host", "port", "user", "password", "connect_timeout"):
        value = database_settings.get(key)
        if value not in (None, ""):
            connection_settings[key] = value
    if not connection_settings.get("host"):
        raise ValueError(
            "Set DATABASE_URL or configure database.host in the selected config file"
        )
    return psycopg.connect(
        **connection_settings, autocommit=True
    ), quote_identifier(configured_schema, "schema")


def image_metadata(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif", "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in (b"avif", b"avis"):
            return "avif", "image/avif"
        if brand in (b"heic", b"heix", b"hevc", b"hevx"):
            return "heic", "image/heic"
    raise ValueError("Image API returned an unsupported or invalid image format")


def oci_object_url(par_url: str, filename: str) -> str:
    parsed = urlsplit(par_url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("--oci-url must be an absolute HTTP(S) PAR URL without credentials")

    encoded_name = quote(filename, safe="")
    if "{filename}" in parsed.path:
        path = parsed.path.replace("{filename}", encoded_name)
    elif parsed.path.endswith("/o"):
        path = f"{parsed.path}/{encoded_name}"
    elif parsed.path.endswith("/o/"):
        path = f"{parsed.path}{encoded_name}"
    else:
        raise ValueError(
            "--oci-url must end in /o or /o/, or contain {filename} in its path"
        )
    return urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ""))


def put_oci_object(url: str, data: bytes, content_type: str) -> None:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("Install jobs/app-tools/python/requirements.txt for OCI uploads.") from exc
    try:
        response = requests.put(
            url,
            data=data,
            headers={"Content-Type": content_type},
            timeout=(15, 300),
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise RuntimeError("OCI upload request failed") from exc
    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"OCI upload failed with HTTP {response.status_code}")


def drive_folder_id(value: str) -> str:
    candidate = value.strip()
    if not candidate:
        raise ValueError("--drive-url must not be empty")
    parsed = urlsplit(candidate)
    if not parsed.scheme and not parsed.netloc:
        return candidate
    if parsed.hostname not in {"drive.google.com", "docs.google.com"}:
        raise ValueError("--drive-url must be a Google Drive folder URL or folder ID")
    query_id = parse_qs(parsed.query).get("id", [None])[0]
    if query_id:
        return query_id
    parts = [part for part in parsed.path.split("/") if part]
    if "folders" in parts:
        index = parts.index("folders")
        if index + 1 < len(parts):
            return parts[index + 1]
    raise ValueError("Could not find a folder ID in --drive-url")


class ImageFromPromptJob:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.config = get_effective_job_config(load_config(args.config), JOB_ID)
        self.logger = get_logger("generate-image-from-prompt", self.config)
        self.database, self.schema = database_connection(
            self.config, args.database, args.schema
        )
        self.table = quote_identifier(args.table, "table")
        self.image_col = quote_identifier(args.image_col, "image column")
        self.prompt_col = quote_identifier(args.prompt_col, "prompt column")
        self.qualified_table = f"{self.schema}.{self.table}"
        self.output_dir = ROOT / "jobs" / "outputs" / "generated-images"

    def fetch_rows(self) -> list[tuple[str, str]]:
        # ctid identifies the selected physical row without requiring a caller-specific ID column.
        rows = self.database.execute(
            f"""SELECT ctid::text, {self.prompt_col}::text
                FROM {self.qualified_table}
                WHERE NULLIF(BTRIM({self.prompt_col}::text), '') IS NOT NULL
                  AND NULLIF(BTRIM({self.image_col}::text), '') IS NULL
                ORDER BY ctid"""
        ).fetchall()
        return [(str(row[0]), str(row[1])) for row in rows]

    def local_filename(self, row_locator: str, extension: str) -> str:
        digest_source = ":".join(
            (self.args.database, self.schema, self.table, row_locator)
        ).encode("utf-8")
        digest = hashlib.sha256(digest_source).hexdigest()[:24]
        return f"image-{digest}.{extension}"

    def upload(self, local_path: Path, image: bytes, content_type: str) -> str:
        if self.args.provider == "oci":
            object_url = oci_object_url(self.args.oci_url, local_path.name)
            put_oci_object(object_url, image, content_type)
            return object_url

        uploaded = upload_drive_file(
            local_path,
            drive_folder_id(self.args.drive_url),
            remote_name=local_path.name,
            mime_type=content_type,
            config=self.config,
        )
        file_id = str(uploaded.get("id", "")).strip()
        if not file_id:
            raise RuntimeError("Google Drive upload returned no file ID")
        return str(uploaded.get("webViewLink") or f"https://drive.google.com/open?id={file_id}")

    def update_image_url(self, row_locator: str, prompt: str, url: str) -> bool:
        cursor = self.database.execute(
            f"""UPDATE {self.qualified_table}
                SET {self.image_col} = %s
                WHERE ctid = %s::tid
                  AND {self.prompt_col}::text IS NOT DISTINCT FROM %s
                  AND NULLIF(BTRIM({self.image_col}::text), '') IS NULL""",
            (url, row_locator, prompt),
        )
        return cursor.rowcount == 1

    def run(self) -> int:
        progress(1, "selecting_rows")
        rows = self.fetch_rows()
        if not rows:
            progress(100, "completed")
            print("No eligible prompt rows found.", flush=True)
            return 0

        self.output_dir.mkdir(parents=True, exist_ok=True)
        total = len(rows)
        uploaded = 0
        stale = 0
        for index, (row_locator, prompt) in enumerate(rows, start=1):
            progress(max(2, int((index - 1) * 100 / total)), "generating_image")
            temp_path = self.output_dir / f".{index}.generating"
            local_path: Path | None = None
            try:
                self.logger.info("Generating image for %s row %s.", self.args.table, row_locator)
                image = text_to_image(
                    prompt,
                    output=temp_path,
                    config=self.config,
                    logger=self.logger,
                )
                extension, content_type = image_metadata(image)
                local_path = self.output_dir / self.local_filename(row_locator, extension)
                temp_path.replace(local_path)

                progress(max(2, int(((index - 1) * 100 + 50) / total)), "uploading")
                image_url = self.upload(local_path, image, content_type)
                uploaded += 1
                if not self.update_image_url(row_locator, prompt, image_url):
                    stale += 1
                    self.logger.warning(
                        "Row %s changed while processing; uploaded image URL was not saved.",
                        row_locator,
                    )
                if self.args.remove_local:
                    local_path.unlink(missing_ok=True)
                progress(int(index * 100 / total), "row_completed")
                print(f"Uploaded {local_path.name}.", flush=True)
            except Exception:
                temp_path.unlink(missing_ok=True)
                self.logger.exception("Image generation/upload failed for row %s.", row_locator)
                raise

        progress(100, "completed")
        print(
            f"Completed {uploaded}/{total} uploads"
            + (f"; skipped {stale} stale database update(s)." if stale else "."),
            flush=True,
        )
        return 0

    def close(self) -> None:
        self.database.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    job = ImageFromPromptJob(args)
    try:
        return job.run()
    finally:
        job.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        progress(100, "failed")
        print(f"Image generation job failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
