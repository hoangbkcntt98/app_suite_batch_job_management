# Sync Anki To Database

Calls AnkiConnect sync, then imports selected Anki note models into app-suite `anki_kanji` and `anki_word` tables.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. Top-level
`anki.api_url` selects AnkiConnect endpoint. Default is
`http://127.0.0.1:8765`. PostgreSQL connection comes from `DATABASE_URL`;
schema comes from `BATCH_JOB_DB_SCHEMA` or URL query string. This job does not
read database credentials from JSON.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/sync_anki_to_database/sync_anki_to_database.py
```

Use `--config PATH` only to override sibling config. Script reads repository `.env` and `.env.local` without replacing already exported environment values.

## Requirements

Anki desktop with AnkiConnect must be reachable. Required note models are `AIKanjiWithImage` and `AIWordWithImage`.
