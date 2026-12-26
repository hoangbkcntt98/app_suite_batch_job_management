# Create Grammar Example Video Jobs

Builds vertical 20-second videos for rows in `grammar_examples`. It uses chat AI for one `video_prompt`, one continuous 20-second video AI request, audio AI for narration, and FFmpeg for subtitle and final media processing.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. Top-level
`database`, `ai.chat`, `ai.video`, `ai.audio`, and `logger` sections are
complete. `job_config.create_grammar_example_video_jobs` contains
`database.schema`; `paths.dataDir`, `paths.outputDir`, `paths.runLogDir`;
`audio_extension`; `ffmpeg_bin`; and `max_retries`.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/create_grammar_example_video_jobs/create_grammar_example_video_jobs.py \
  --pattern-id 42 --step 1
```

Use `--example-id` for one row, `--limit` for a batch cap, and `--force` to replace an existing output.

## Requirements

FFmpeg and FFprobe must be on `PATH` unless `ffmpeg_bin` is absolute. Required AI services and database tables must already exist.
