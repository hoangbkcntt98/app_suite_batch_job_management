# MeTruyenChu EPUB Job

Crawls an allowed MeTruyenChu novel into PostgreSQL and builds an EPUB. It can also polish saved Vietnamese chapters through chat AI.

## Config

Normal crawl uses `DATABASE_URL` and optional `BATCH_JOB_DB_SCHEMA`; its
top-level `database` section is not used by current code. Local config is read
only with `--super-translate`. It is standalone (`inherit_app_tools: false`)
and contains full `ai.chat`, with translation `temperature`, `max_tokens`, and
timeout overrides under `job_config.metruyenchu_epub_job`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/metruyenchu_epub_job/metruyenchu_epub_job.py \
  --url "https://metruyenchu.com.vn/example" --max-chapters 10
```

Use `--epub` to build from chapters already stored in database. Use `--super-translate` only after chat AI is configured. `--output-dir` defaults to `jobs/outputs/ebooks`.

## Requirements

Only HTTPS URLs on `metruyenchu.com.vn` or `metruyenchuvn.com` are accepted. Database access is required even for EPUB mode.
