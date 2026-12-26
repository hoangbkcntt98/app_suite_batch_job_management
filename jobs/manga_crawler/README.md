# Manga Crawler

Crawler implementation for one manga site. Site selectors live in `config.json` or in `crawler_sites` when run with `--site-key`.

## Config

Direct-config mode requires `site_key`, `base_url`, `list`, `detail.chapters`,
and `reader` selector objects. `inherit_app_tools` is `false`; this config does
not use app-tools. Current `config.json` is populated from local site
configuration. `config.json.example` is intentionally non-routable.

Database and storage use environment variables: `DB_DIALECT`, `DATABASE_URL` or `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USER`/`DB_PASSWORD`, `MANGA_DB_SCHEMA`, and optional `MANGA_IMAGE_STORAGE`. Optional tuning: `CRAWLER_DELAY`, `CRAWLER_REQUEST_RETRIES`, `CRAWLER_USER_AGENT`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/manga_crawler/manga_crawler.py \
  --config jobs/manga_crawler/config.json --max-chapters 3
```

Use `--site-key` to load selector config from database. `--chapter-id` crawls one chapter. `--crawl-images` stores reader images. `--reset` deletes crawler data before crawling.

## Requirements

Run database migrations first. Treat `--reset` as destructive. Follow target site terms and rate limits.
