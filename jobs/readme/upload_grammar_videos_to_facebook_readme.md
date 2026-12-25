# `upload_grammar_videos_to_facebook.py`

## Purpose

Upload generated `grammar_patterns.video_path` files to the configured Facebook
Page. The job generates a Japanese caption for each lesson, publishes the
video, and writes the Facebook video ID, permalink, caption, response, and
upload status back to the same grammar record.

Rows with a non-empty `facebook_video_id` are permanently excluded, so a video
that was successfully uploaded is not posted again.

## Run

Run from the repository root:

```bash
jobs/app-tools/.venv/bin/python jobs/upload_grammar_videos_to_facebook.py \
  --config jobs/app-tools/config.json
```

- `--limit N`: upload at most `N` eligible videos. Defaults to `1`.
- `--schema NAME`: PostgreSQL schema for `grammar_patterns`. It defaults to
  `job_config.upload_grammar_videos_to_facebook.schema`, then the schema used
  by `create_grammar_video_jobs`.
- `--retry-failed`: retry rows whose prior upload failed. Failed rows are not
  retried automatically.
- `--verbose`: enable DEBUG logs.

Example:

```bash
jobs/app-tools/.venv/bin/python jobs/upload_grammar_videos_to_facebook.py \
  --config jobs/app-tools/config.json \
  --limit 3
```

## Configuration

Facebook credentials use the shared `facebook` section. Caption generation uses
the shared `ai.chat` section. If Chat AI is unavailable, the job uses a
Japanese built-in caption template instead of blocking the upload.

Optional job settings:

```json
{
  "job_config": {
    "upload_grammar_videos_to_facebook": {
      "schema": "app_suite",
      "video_path_mappings": {
        "/old/server/grammar-output": "/current/server/grammar-output"
      },
      "facebook_upload": {
        "page_id": "YOUR_FACEBOOK_PAGE_ID",
        "extra_fields": {}
      }
    }
  }
}
```

`video_path_mappings` optionally maps an outdated local path prefix stored in
`video_path` to the mounted location currently available to this job.
`facebook_upload` accepts `page_id`, `scheduled_publish_time`, and
`extra_fields`. The job always sets the Facebook title from the grammar pattern
and description from the generated caption.

## Record fields and states

The job adds missing Facebook columns to `grammar_patterns` when it starts:

- `facebook_upload_status`: `uploading`, `uploaded`, or `failed`.
- `facebook_video_id`: successful Facebook video ID; this is the no-repost
  flag.
- `facebook_video_url`: Facebook's returned permalink when available, otherwise
  `https://www.facebook.com/{page_id}/videos/{video_id}/`; it is returned in
  the job's JSON output and stored on the grammar record.
- `facebook_caption`, `facebook_response`, `facebook_error`, and timestamps:
  publishing audit data.

The row is marked `uploading` before the network call. It is only marked
`uploaded` after Facebook returns a video ID and the job has saved that ID and
the Facebook link. A process interrupted while uploading remains `uploading`
and is skipped automatically to avoid a possible duplicate Facebook post. The
same protection applies if Facebook accepts an upload but the database write
fails: the job leaves the row as `uploading` instead of retrying a post that
may already exist.
