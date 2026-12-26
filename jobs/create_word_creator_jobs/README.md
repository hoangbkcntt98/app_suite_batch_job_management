# Create WordCreator Jobs

Creates Japanese-reading quiz videos for supplied Kanji sources. It reads Anki data, asks chat AI for distractors, renders HTML through Node, and writes video metadata to PostgreSQL.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. Top-level
`database`, `ai.chat`, and `logger` sections are complete.
`job_config.create_word_creator_jobs` contains `database.schema`, `node_bin`,
and paths for data, output, renderer output, template, renderer script, and
audio. `anki_schema` selects schema containing `anki_kanji` and `anki_videos`.
Add top-level `anki_database` to override default Anki connection; otherwise
job uses primary connection with database name `anki`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/create_word_creator_jobs/create_word_creator_jobs.py \
  --source "生" --duration 10 --fps 25
```

Repeat `--source` for more Kanji. Use `--fixed-fps` to prevent GIF FPS auto
detection. `--anki-schema` overrides configured Anki schema.

## Requirements

Node, FFmpeg, renderer assets, audio asset, AI chat access, and PostgreSQL are required. `VIDEO_OUTPUT_DIR`, `VIDEO_DATA_DIR`, and `VIDEO_WORD_CREATOR_OUTPUT_DIR` override configured paths.
