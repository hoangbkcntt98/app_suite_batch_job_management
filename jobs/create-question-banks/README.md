# Create Question Banks

Generates unreviewed Quiz Hub questions for existing topics and certifications.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. It contains full
`database` and `ai.chat` sections. `quiz_hub.schema` selects PostgreSQL schema
when `DATABASE_URL` has no `schema` query parameter. For SQLite, set
`quiz_hub.sqlite_path` to an existing Quiz Hub database.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/create-question-banks/create-question-banks.py \
  -n 10 -limit 1000
```

Optional filters: `-topic`, `-cert`, and `-section`. `-limit 0` disables per-topic cap. `-ai_base_url` and `-ai_api_key` override local AI config; avoid passing secrets on command line.

## Requirements

Set `DATABASE_URL` for PostgreSQL, or `quiz_hub.sqlite_path` for SQLite. Local `ai.chat.base_url`, `model`, and API credential must be configured.
