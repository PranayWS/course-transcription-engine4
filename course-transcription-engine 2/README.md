# GCP Course Creation Engine

Batch pipeline and browser control panel for turning videos into transcript files, then into a course planning sheet that keeps the original video URL as the reference for every generated lesson row.

## What This Builds

1. Browser UI for creating transcription tasks.
2. Inputs from Google Drive public links, GCS files/folders, uploads, public video/audio URLs, and Cloudflare R2 public links.
3. Engine selection: Google Speech-to-Text, Whisper tiny, Whisper small, or Whisper large-v3-turbo.
4. MP3 conversion with `ffmpeg`, saved to GCS.
5. Transcript JSON/TXT files saved to GCS.
6. Task progress, waiting queue, status, and history.
7. Course CSV builder from transcript JSON files.

## GCS Layout

Recommended bucket structure:

```text
gs://YOUR_BUCKET/raw-videos/
gs://YOUR_BUCKET/audio/
gs://YOUR_BUCKET/transcripts/
gs://YOUR_BUCKET/course-sheets/
```

## Setup

Install `ffmpeg` and authenticate with Google Cloud:

```bash
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

Install Python dependencies:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Whisper support is best installed with Python 3.10-3.12. The Dockerfile uses Python 3.11.

Enable APIs:

```bash
gcloud services enable storage.googleapis.com speech.googleapis.com
```

## Run The Web Control Panel

Set bucket defaults:

```bash
export RAW_UPLOAD_PREFIX=gs://YOUR_BUCKET/raw-uploads/
export DEFAULT_AUDIO_PREFIX=gs://YOUR_BUCKET/audio/
export DEFAULT_TRANSCRIPT_PREFIX=gs://YOUR_BUCKET/transcripts/
export COURSE_ENGINE_DATA_DIR=/tmp/course-engine
```

Start the app:

```bash
python -m course_engine serve --host 0.0.0.0 --port 8080
```

Open:

```text
http://localhost:8080
```

For GCP VM deployment, see `deploy-gce-vm.md`.

For bucket permissions and service account setup, see `gcp-authorization.md`.

For the full course-creation roadmap after transcription, see `course-creation-blueprint.md`.

## Transcribe Videos

Dry-run first:

```bash
python -m course_engine transcribe \
  --project-id YOUR_PROJECT_ID \
  --input-prefix gs://YOUR_BUCKET/raw-videos/ \
  --audio-prefix gs://YOUR_BUCKET/audio/ \
  --transcript-prefix gs://YOUR_BUCKET/transcripts/ \
  --language-code en-IN \
  --dry-run
```

Run for 5 videos:

```bash
python -m course_engine transcribe \
  --project-id YOUR_PROJECT_ID \
  --input-prefix gs://YOUR_BUCKET/raw-videos/ \
  --audio-prefix gs://YOUR_BUCKET/audio/ \
  --transcript-prefix gs://YOUR_BUCKET/transcripts/ \
  --language-code en-IN \
  --limit 5
```

Run all videos:

```bash
python -m course_engine transcribe \
  --project-id YOUR_PROJECT_ID \
  --input-prefix gs://YOUR_BUCKET/raw-videos/ \
  --audio-prefix gs://YOUR_BUCKET/audio/ \
  --transcript-prefix gs://YOUR_BUCKET/transcripts/ \
  --language-code en-IN
```

## Build Course Sheet

```bash
python -m course_engine build-course-sheet \
  --transcript-prefix gs://YOUR_BUCKET/transcripts/ \
  --output-uri gs://YOUR_BUCKET/course-sheets/course_sheet.csv
```

The CSV includes:

- source video URL
- transcript URL
- lesson title
- lesson summary
- lesson text
- start and end timestamps
- suggested quiz questions

## Notes

- Start with `--limit 5` before processing all 1000 videos.
- Keep Cloud Speech-to-Text quota and pricing in mind before the full run.
- For production scale, run this inside Cloud Run Jobs with a low concurrency first, then increase gradually.
