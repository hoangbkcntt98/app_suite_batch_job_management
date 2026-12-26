# Create All WordCreator Jobs

Finds eligible Kanji in Anki, then runs `create_word_creator_jobs.py` once for each source. It does not create video content itself.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. It contains full
`database`, `ai.chat`, and `logger` sections plus
`job_config.create_all_word_creator_jobs` runtime options:

- `duration`: default `10` seconds.
- `fps`: default `25`.
- `fixed_fps`: default `false`.
- `step`: default `1` concurrent child process.
- `limit`: optional maximum number of Kanji sources; unset means all sources.
- `schema`: schema containing `anki_kanji` and `anki_videos`.

CLI values override these settings. Without CLI values, job reads config.
Parent always passes its resolved config path, media options, and Anki schema
to each child. `job_config.create_word_creator_jobs` in this file therefore
contains child database, path, and renderer settings.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/create_all_word_creator_jobs/create_all_word_creator_jobs.py \
  --step 2 --duration 15 --fps 30 --schema app_suite
```

Use `--fixed-fps` or `--no-fixed-fps` to override config. `--step` controls
parallel source jobs; start low because each task calls AI, Node, and FFmpeg.
Use `--limit 1` to process only the first eligible Kanji source.
Schema names are validated before being inserted into SQL.

## Requirements

Configure primary and Anki PostgreSQL access through `DATABASE_URL` and, optionally, `VIDEO_ANKI_DATABASE_URL`. Install `node` and dependencies listed in `create_all_word_creator_jobs_requirements.txt`.
