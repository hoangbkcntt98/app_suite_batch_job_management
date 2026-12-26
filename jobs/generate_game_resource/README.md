# Generate Game Resource

Creates missing Japanese Lab game resources. Current implementation generates Kanji Rush distractor readings from `anki_kanji` data using chat AI.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. It contains full
`database`, `ai.chat`, and `logger` sections.
`job_config.generate_game_resource.database.schema` selects output schema.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/generate_game_resource/generate_game_resource.py \
  --limit 10
```

Run `--setup-only` first to create or validate table structure without calling AI. `--limit` must be positive.

## Requirements

PostgreSQL must contain Anki source tables. Local chat AI must be configured.
