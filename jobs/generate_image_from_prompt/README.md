# Generate Image From Prompt

Finds rows with a prompt and empty image URL, generates each image, uploads it, then saves returned URL into same row.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. It contains full
`database`, `ai.image`, `google`, and `logger` sections. Google credential
paths are absolute because config location differs from app-tools.
`job_config.generate_image_from_prompt.database.schema` is default PostgreSQL
schema. Provider target remains CLI input because it is run-specific. Keep OCI
PAR URLs and Drive folder URLs out of committed config.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/generate_image_from_prompt/generate_image_from_prompt.py \
  --provider oci --oci-url "https://bucket.example/object-prefix" \
  --database app_suite_db --table prompts --prompt-col prompt --image-col image_url
```

For Google Drive, use `--provider google-drive --drive-url FOLDER_URL`. `--remove-local=false` keeps generated files under `jobs/outputs/generated-images`.

## Requirements

Image provider config and PostgreSQL access are required. Google Drive mode also requires local Google OAuth or service-account configuration.
