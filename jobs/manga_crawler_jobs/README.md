# Manga Crawler Job Runner

Launches `jobs/manga_crawler/manga_crawler.py` as managed process with log and lock files. Web app should call this wrapper, not crawler implementation.

## Config

Without `--site-key`, wrapper passes this directory's `config.json` to crawler.
That file has same selector schema as `jobs/manga_crawler/config.json` and sets
`inherit_app_tools: false`. Database and storage values come from `--env-file`
or process environment; default is repository `.env`.

Important environment variables: `MANGA_CRAWLER_PYTHON`, `MANGA_CRAWLER_LOG`, `MANGA_DB_SCHEMA`, `MANGA_DB_*` or `DB_*`, and `MANGA_IMAGE_STORAGE`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/manga_crawler_jobs/manga_crawler_jobs.py \
  --site-key mangarw-base --max-chapters 3
```

Use `--config jobs/manga_crawler_jobs/config.json` for direct selector config. `--python-bin` selects crawler Python. `--reset` is destructive.

## Requirements

Crawler dependencies must be installed. Wrapper prevents overlapping runs for same site or config. Inspect configured log file when process exits nonzero.
