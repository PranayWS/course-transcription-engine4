from __future__ import annotations

from dataclasses import dataclass


TASK_STATUSES = {"queued", "running", "done", "failed"}


@dataclass(frozen=True)
class TaskRequest:
    source_type: str
    source_value: str
    engine: str
    transcript_prefix: str
    audio_prefix: str
    language_code: str = "en-IN"
    save_mp3: bool = True


ENGINES = {
    "google_speech": "Google Speech-to-Text",
    "whisper_tiny": "Whisper tiny",
    "whisper_small": "Whisper small",
    "whisper_large_turbo": "Whisper large-v3-turbo",
}


SOURCE_TYPES = {
    "google_drive": "Google Drive public file",
    "google_drive_folder": "Google Drive public folder",
    "gcs": "Google Cloud Storage file",
    "gcs_folder": "Google Cloud Storage folder",
    "upload": "Uploaded video",
    "public_url": "Public video/audio URL",
    "r2": "Cloudflare R2 public file",
}
