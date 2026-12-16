# `metruyenchu_epub_job.py`

Fetches chapter pages from a MeTruyenChu book, upserts chapter text into
`metruyenchu_novels` / `metruyenchu_chapters`, then builds an EPUB from saved
chapters for Kindle sideloading.

Run database migrations first:

```bash
npm run db:migrate
```

Install crawler dependencies into the Python environment used by the batch
scheduler:

```bash
python3 -m pip install requests beautifulsoup4 psycopg2-binary
```

Run manually:

```bash
jobs/app-tools/.venv/bin/python jobs/metruyenchu_epub_job.py \
  --url https://metruyenchu.com.vn/gia-toc-xoa-ten-ngay-dau-tien-ban-thuong-vo-than-than-the \
  --max-chapters 10
```

`--max-chapters 0` (default) follows each chapter's `a.next` link until the
last chapter. Chapters already in the database are skipped using their saved
next-chapter link; rerun `npm run db:migrate` once to add/backfill that link
column for earlier crawls. Empty chapter bodies are skipped, and EPUB creation
continues from the remaining saved chapters. `--delay` defaults to 0.5 seconds.
EPUB output defaults to `jobs/outputs/ebooks/`; override with `--output-dir`.

Use `--super-translate` to edit crawled Vietnamese text with the OpenAI-compatible
chat endpoint configured under `ai.chat` in the supplied config file. Source
text remains in `content`; edited text and timestamp are stored in
`translated_content` / `translated_at`. Existing chapters are translated
without re-crawling; chapters with a saved translation skip both operations.
When this flag is enabled, EPUB uses translated text where available.

Add `--epub` with `--super-translate` to process database chapters only: it
translates stored chapters missing a translation and builds the EPUB without
requesting any website pages. With `--epub` alone, it exports stored chapters
without translation. If any chapter is still untranslated (for example, an AI
request fails), the job still creates the EPUB using source `content` for the
entire book; it uses `translated_content` only when every stored chapter has a
translation.

```bash
jobs/app-tools/.venv/bin/python jobs/metruyenchu_epub_job.py \
  --config jobs/app-tools/config.json \
  --url https://metruyenchu.com.vn/gia-toc-xoa-ten-ngay-dau-tien-ban-thuong-vo-than-than-the \
  --max-chapters 10 \
  --super-translate \
  --epub
```

To schedule through the app, create a job with script path
`jobs/metruyenchu_epub_job.py`, a config path accepted by the scheduler (for
example `jobs/app-tools/config.json`), and args:

```json
["--url", "https://metruyenchu.com.vn/gia-toc-xoa-ten-ngay-dau-tien-ban-thuong-vo-than-than-the", "--max-chapters", "0"]
```

The crawler follows HTTPS pages only on `metruyenchu.com.vn` and its observed
canonical host `metruyenchuvn.com`. Use only where you have permission to copy
and store the source text.
