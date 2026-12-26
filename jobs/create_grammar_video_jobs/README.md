# Create Grammar Video Jobs

Generates one JLPT grammar lesson video. It can generate grammar content, images, audio, rendered video, then optionally publish to Facebook or YouTube.

## Config

`config.json` is standalone: `inherit_app_tools` is `false`. Top-level
`database`, all four `ai` services, `logger`, `facebook`, `youtube`, and
`google` sections are complete. `job_config.create_grammar_video_jobs`
contains `database.schema`; `paths.dataDir`, `paths.outputDir`,
`paths.runLogDir`; `audio_extension`; and `ffmpeg_bin`. Google credential
paths are absolute because config location differs from app-tools.

## Run

```bash
jobs/app-tools/.venv/bin/python jobs/create_grammar_video_jobs/create_grammar_video_jobs.py \
  --pattern-id 7
```

`--generate_content` requires `--pattern-id` and skips rendering. `--force` replaces completed artifacts. `--sync-example` imports saved example data. `--facebook` and `--youtube` accept JSON publish payloads.

## Requirements

FFmpeg must be available. Database grammar tables and configured chat, image, and audio providers are required.
