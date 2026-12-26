# Upload Grammar Videos To Facebook

Claims generated grammar videos, creates Japanese caption through chat AI when available, uploads to configured Facebook Page, then records upload result.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. Top-level
`database`, `ai.chat`, `facebook`, and `logger` sections are complete.
`job_config.upload_grammar_videos_to_facebook` contains `database.schema`,
`video_path_mappings`, and optional `facebook_upload`. `facebook_upload`
supports only `page_id`, `scheduled_publish_time`, and `extra_fields`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/upload_grammar_videos_to_facebook/upload_grammar_videos_to_facebook.py \
  --limit 1
```

Use `--retry-failed` only for failed rows. Do not rerun rows left `uploading`; they may already be posted.

## Requirements

Configured Facebook Page token and reachable video path are required. Validate `video_path_mappings` after storage mount changes.
