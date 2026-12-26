# Jobs

Compose mounts this directory read-only at `/app/jobs` for the web UI. The
existing scheduler runs on the host, using its own Python environment and
writing logs and outputs here. Do not start a second scheduler.

## Job layout

```text
jobs/job1/
  job1.py
  job1_requirements.txt
  config.json.example
  config.json            # local, ignored by Git
```

On a new checkout copy each template to its sibling `config.json`, without
replacing existing configuration. Review settings before scheduling a job;
the crawler templates use a non-routable example site. A job with no pip
dependencies can leave its requirements file empty.

```bash
cp -n jobs/job1/config.json.example jobs/job1/config.json
jobs/app-tools/.venv/bin/python -m pip install -r jobs/job1/job1_requirements.txt
```

Minimal config-aware entrypoint (no network or database required):

```python
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from job_interface import get_job_setting, load_job_config

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    config = load_job_config(__file__, args.config)
    print(get_job_setting(config, "job1", "settings", "message", "ready"))
```

`load_job_config` reads the adjacent file regardless of the working directory.
Current packages use `"inherit_app_tools": false` and contain all required
sections locally. `config.json` is ignored by Git; `config.json.example` has
placeholders. With standalone config, Google/YouTube credential file paths
must be absolute or relative to that job directory. Setting
`"inherit_app_tools": true` remains supported for jobs that intentionally
merge shared app-tools config; then those paths remain relative to app-tools.
`get_job_setting` and `get_effective_job_config` keep their existing precedence.

Click **Làm mới danh sách Python** after adding a package. Discovery needs no
rebuild. Installing dependencies on the scheduler host is an operator action,
never automatic. Rebuild the web image only if its **Usage** environment needs
new dependencies or its Next.js code changes. Only trusted operators should
have write access to `jobs/`.

Flat `jobs/<job>.py` entrypoints no longer exist. Existing schedules must use
`jobs/<job>/<job>.py`; leave Config file blank to load that job's sibling
`config.json`. Saved explicit config paths remain supported. When rolling out
this change rebuild the web image and reload the existing host scheduler after
active runs finish; do not launch a second worker.

On the schedule form, select a job and click **Usage** for its CLI help
(`--help` or `--usage` on the command line). **Example params** fills the
Python key-value rows without running the job. It fills keys only; enter each
required value before saving. Empty values are omitted so the job uses its
default. Boolean options accept `true` or `false`. Use **Thêm tham số** to add
a row and **×** to remove one. Leave the config field blank for the sibling default.
The scheduler supplies `--config` only for an explicit different file or a legacy job.

Register runnable job entrypoints and their argument templates in
`app/lib/jobExamples.ts`. Do not register schedulers, tests or helper modules:
the Usage endpoint invokes the registered entrypoint with `--help`.

Each package has its own `README.md` with configuration and run commands:

- [Grammar lesson generator](create_grammar_video_jobs/README.md)
- [Grammar example video generator](create_grammar_example_video_jobs/README.md)
- [Grammar video Facebook uploader](upload_grammar_videos_to_facebook/README.md)
- [Image-from-prompt generator](generate_image_from_prompt/README.md)
- [Manga crawler runner](manga_crawler_jobs/README.md)

## Manga crawler job

`manga_crawler_jobs.py` runs crawler logic maintained in
`jobs/manga_crawler/manga_crawler.py`. Web routes use this job entrypoint; crawler execution
does not depend on `/home/opc/manga-crawler/generic_manga_crawler.py`.

```bash
jobs/app-tools/.venv/bin/python -m pip install \
  -r jobs/manga_crawler/manga_crawler_requirements.txt
jobs/app-tools/.venv/bin/python jobs/manga_crawler_jobs/manga_crawler_jobs.py \
  --site-key mangarw-base-harem-isekai-adventure-copy \
  --chapter-id 3035582 \
  --python-bin jobs/app-tools/.venv/bin/python
```

See `manga_crawler_jobs/README.md` for options and environment mapping.

## Grammar video job

Shared job configuration helpers live in `jobs/job_interface.py`. Each job
defines its own `JOB_ID` and uses `get_job_setting()` or
`get_effective_job_config()` so one job's overrides cannot affect another.

`create_grammar_video_jobs.py` reads settings from
`job_config.create_grammar_video_jobs` in its local or inherited configuration. Other
jobs can keep their settings under their own job ID. Job-specific values take
precedence; missing values fall back to the matching app-tools config setting,
then to the documented default.

```json
{
  "job_config": {
    "create_grammar_video_jobs": {
      "schema": "openclaw",
      "dataDir": "data",
      "outputDir": "outputs",
      "audio_extension": "mp3",
      "ffmpeg_bin": "ffmpeg",
      "ai": {
        "image": {
          "model": "YOUR_IMAGE_MODEL"
        }
      }
    }
  }
}
```

- `dataDir`: directory for generated content JSON, scripts, images, and audio.
  Job writes files under a `YYYYMMDD` subdirectory. Falls back to `paths.dataDir`,
  then `data`.
- `schema`: PostgreSQL schema for grammar tables and functions. `--schema`
  overrides this; otherwise falls back to `database.schema`, then `default`.
- `outputDir`: directory for rendered video files. Job writes videos under a
  `YYYYMMDD` subdirectory. Falls back to `paths.outputDir`, then `outputs`.
- `audio_extension`: generated audio file extension, without or with a leading
  dot. Falls back to `ai.audio.request_options.response_format`, then `mp3`.
- `ffmpeg_bin`: FFmpeg executable name or path used to render video segments.
  Falls back to `ffmpeg`.
- `ai`: optional per-job overrides for app-tools AI settings, such as
  `ai.image.model` or `ai.image.request_options.size`. Unspecified fields
  continue using the corresponding top-level `ai` settings.

Relative paths resolve from the directory where the command runs. Install
FFmpeg and make it available through `PATH`, or set `ffmpeg_bin` to its path.
When launched from the Video Creator screen, `dataDir` and `outputDir` must
resolve to the same directories as `VIDEO_DATA_DIR` and `VIDEO_OUTPUT_DIR`.
The Next.js server needs access to this config, Python environment, and FFmpeg.

The Patterns screen has a **Run app-suite Python Job** button. It starts the
job server-side, records it in Run History, and shows its log there. Set
`VIDEO_GRAMMAR_JOB_PYTHON` to override the default
`jobs/app-tools/.venv/bin/python` executable.

Run from the repository root:

```bash
python jobs/create_grammar_video_jobs/create_grammar_video_jobs.py \
  --schema openclaw \
  --pattern-id 7
```

`--pattern-id` is optional; without it, the job claims the next grammar
pattern without `video_path`. Add `--force` to allow selecting completed
patterns and overwrite generated files. Both modes skip patterns with an
incomplete run. `--schema` overrides
`job_config.create_grammar_video_jobs.schema`; `database.schema` is fallback
when neither is set. Add `--verbose` to enable detailed DEBUG logs:

```bash
python jobs/create_grammar_video_jobs/create_grammar_video_jobs.py \
  --schema openclaw \
  --pattern-id 7 \
  --verbose
```

## Grammar example video job

`create_grammar_example_video_jobs.py` generates one 20-second Japanese
grammar-example video from `grammar_examples.example_ja`. It analyzes the
sentence with Chat AI, generates two consecutive 10-second clips, adds the
Japanese dialogue subtitle with FFmpeg, then validates and saves the MP4 under
`outputDir/YYYYMMDD`.

Run from the repository root:

```bash
jobs/app-tools/.venv/bin/python jobs/create_grammar_example_video_jobs/create_grammar_example_video_jobs.py \
  --schema openclaw \
  --pattern-id 42 \
  --step 4
```

`--example-id` and `--pattern-id` are optional filters. Add `--force` to
replace an existing output video. `--step` sets maximum concurrent example
video tasks; it defaults to `1`. Configure AI chat/video/audio services under
top-level `ai` in its local config; job-specific overrides belong under
`job_config.create_grammar_example_video_jobs`.

## WordCreator job

`jobs/create_word_creator_jobs/create_word_creator_jobs.py` reads matching Anki notes, generates four
Japanese readings with `ai.chat`, renders each quiz from the WordCreator HTML
template, and saves quiz/video metadata to the Video Creator database. Configure
the database, `ai.chat`, output paths, and optional Anki database in its local
`config.json`. Install Python dependencies from
`jobs/app-tools/python/requirements.txt`.
Set `job_config.create_word_creator_jobs.node_bin` and its
`paths.wordCreatorOutputDir`, `paths.templatePath`, and `paths.rendererPath`
values to select Node and WordCreator assets. `paths.audioPath` selects the WAV
track mixed into each generated video.

Run from the repository root:

```bash
jobs/app-tools/.venv/bin/python jobs/create_word_creator_jobs/create_word_creator_jobs.py \
  --source 生 \
  --source 行 \
  --duration 10 \
  --fps 25
```

Run every eligible Kanji source with up to four tasks at once:

```bash
jobs/app-tools/.venv/bin/python jobs/create_all_word_creator_jobs/create_all_word_creator_jobs.py \
  --step 4
```

`--step` sets maximum concurrent Kanji source tasks for this batch runner.
It defaults to `1`; values below `1` are rejected.

`DATABASE_URL` selects shared database/schema; `VIDEO_ANKI_DATABASE_URL` can
override external Anki storage. `VIDEO_OUTPUT_DIR`, `VIDEO_DATA_DIR`, and
`VIDEO_WORD_CREATOR_OUTPUT_DIR` can override output paths. Add
`--fixed-fps` to disable automatic GIF FPS matching. The command exits nonzero
if any item fails.

## Grammar job watchers

Run either grammar video job repeatedly with app-tools virtualenv Python.
Each watcher has its own log, PID, interval, and lock files beside configured
`logger.file`; lock prevents overlapping runs.

Define multiple watchers in `jobs/app-tools/config.json`, using `file` for the
job directory name and `args` for job-specific arguments. A watcher defaults
to `jobs/<file>/config.json`; `config` can override that path. Legacy
`python_config` remains supported as a shared default. Set optional `interval`
(seconds) or `one_time` (default false). Watcher adds `--config <path>`
automatically. See `jobs/watchers.example.json`.

```bash
jobs/watcher.sh start --config jobs/app-tools/config.json
jobs/watcher.sh status --config jobs/app-tools/config.json
jobs/watcher.sh status --all
jobs/watcher.sh stop --all
```

For `start` and `status`, `--config` immediately after action names JSON
containing `watchers`; it is not passed to jobs. `status --config` shows every
watcher in that JSON; `status --all` shows all watcher PID files found in the
repo. `stop --all` stops all active watchers, including watchers launched
individually.

```bash
jobs/watcher.sh start create_grammar_example_video_jobs --one-time --example-id 1801
jobs/watcher.sh start create_grammar_video_jobs --interval 10
jobs/watcher.sh start create_grammar_example_video_jobs --interval 10 --schema openclaw --limit 10
jobs/watcher.sh status create_grammar_video_jobs
jobs/watcher.sh stop create_grammar_video_jobs
jobs/watcher.sh status create_grammar_example_video_jobs
jobs/watcher.sh stop create_grammar_example_video_jobs
```

Pass normal job options after watcher options, for example `--schema openclaw`
or `--example-id 1801`. Add `--one-time` to invoke the Python job once and exit
without waiting for another interval. Each job writes to its own
`{job_name}_watcher.log`.

## Japanese Lab game resources

`generate_game_resource.py` creates `{schema}.game_resources` and generates
Kanji Rush answer sets for `anki_kanji.RequiredVocabulary`. Correct readings
come from the matching `anki_word.Reading`, then exact kanji vocabulary
annotations as fallback. Kanji Rush `resource_id` stores matching
`anki_kanji.anki_note_id`; existing rows keyed by `anki_kanji.id` are migrated
without replacing their generated data. AI generates only the three incorrect
readings.

```bash
jobs/app-tools/.venv/bin/python jobs/generate_game_resource/generate_game_resource.py \
  --setup-only
jobs/watcher.sh start generate_game_resource --one-time --limit 10
jobs/watcher.sh start generate_game_resource --interval 300
```

The table supports `word_blitz`, `kanji_rush`, and `grammar_sprint`; Kanji Rush
resources use `resource_table = 'anki_kanji'`. Configure distractor generation
through `ai.chat` in its local config. Rows with missing or stale
`resource_data` are retried on later runs.

## Optional social publishing

Without `--facebook` or `--youtube`, the job only generates the video. Pass
either option with a JSON object to publish after generation:

```bash
python jobs/create_grammar_video_jobs/create_grammar_video_jobs.py \
  --pattern-id 7 \
  --facebook '{"description":"JLPT N1 grammar lesson"}' \
  --youtube '{"title":"JLPT N1 Grammar","tags":["JLPT","Japanese"]}'
```

Facebook payload accepts `page_id`, `description`, `title`,
`scheduled_publish_time`, and `extra_fields`. YouTube payload accepts `title`,
`description`, `tags`, `category_id`, `privacy_status`, `made_for_kids`,
`contains_synthetic_media`, and `publish_at`. Generated pattern title and reel
caption provide defaults for `title` and `description`; local `facebook` and
`youtube` settings provide credentials and remaining upload defaults.

Configure per-job AI image settings under
`job_config.create_grammar_video_jobs.ai.image`. These settings override
matching top-level `ai.image` values; omitted values use top-level settings.
The job passes this merged configuration to `text_to_image()`.

## Grammar video Facebook uploader

`upload_grammar_videos_to_facebook.py` publishes existing
`grammar_patterns.video_path` files independently of video generation. It
uploads one eligible video by default, creates an engaging Japanese caption
with `ai.chat`, and stores `facebook_video_url` on the grammar record. A
non-empty `facebook_video_id` is the no-repost flag.

```bash
jobs/app-tools/.venv/bin/python jobs/upload_grammar_videos_to_facebook/upload_grammar_videos_to_facebook.py \
  --limit 1
```

Use `--retry-failed` only to retry a row marked `failed`; rows left
`uploading` after an interrupted attempt are skipped to protect against
duplicate posts. See `upload_grammar_videos_to_facebook/README.md` for all
settings and record fields.

## Image-from-prompt job

`generate_image_from_prompt.py` finds rows where `--prompt-col` is non-empty
and `--image-col` is empty, generates an image through the configured
`ai.image` provider, uploads it, then saves the resulting URL in `--image-col`.
It uses `DATABASE_URL` for PostgreSQL host and credentials, or the selected
config file's `database` connection settings; `--database` selects the target
database. `--schema` is optional and defaults to `database.schema` in the
config, the `schema` query parameter in `DATABASE_URL`, or `public`.

OCI is the default provider and requires an object-storage bucket PAR URL:

```bash
jobs/app-tools/.venv/bin/python jobs/generate_image_from_prompt/generate_image_from_prompt.py \
  --database quiz_hub \
  --schema public \
  --table questions \
  --prompt-col image_prompt \
  --image-col image \
  --oci-url 'https://objectstorage.example.com/p/REDACTED/n/NAMESPACE/b/BUCKET/o/'
```

The PAR URL must end in `/o` or `/o/`; a path containing `{filename}` is also
accepted. Do not save a PAR token in Git. For Google Drive, configure the
`google` credentials in local config, share the destination folder with that
account, and use its folder ID or folder URL:

```bash
jobs/app-tools/.venv/bin/python jobs/generate_image_from_prompt/generate_image_from_prompt.py \
  --provider google-drive \
  --drive-url 'https://drive.google.com/drive/folders/FOLDER_ID' \
  --database quiz_hub \
  --table questions \
  --prompt-col image_prompt \
  --image-col image
```

`--config` is optional and defaults to the standard app-tools config.
`--remove-local` defaults to true; pass `--no-remove-local` to keep generated
files in `jobs/outputs/generated-images`. Run `--usage` or `--help` for the
complete parameter list.

## Web schedule runner

The Batch Job Management web page records schedules in the database, but a
persistent scheduler process must claim and run them. On this host, install
and enable the provided systemd unit:

```bash
sudo cp deploy/batch-job-scheduler.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now batch-job-scheduler
```

The service uses `.env`, runs with the app-tools virtual environment, and
creates rows for every execution in **Execution Telemetry**. Check it with:

```bash
systemctl status batch-job-scheduler
journalctl -u batch-job-scheduler -f
```
