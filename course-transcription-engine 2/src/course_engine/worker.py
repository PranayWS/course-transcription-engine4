from __future__ import annotations

import json
import tempfile
import threading
import time
from pathlib import Path

from google.cloud import storage

from . import gcs
from .engines import transcribe_with_google, transcribe_with_whisper
from .job_store import JobStore
from .media import convert_to_mp3, require_ffmpeg
from .sources import download_source
from .transcriber import safe_stem


class QueueWorker:
    def __init__(self, store: JobStore, poll_seconds: int = 3):
        self.store = store
        self.poll_seconds = poll_seconds
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="transcription-worker", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            task = self.store.next_queued()
            if task is None:
                time.sleep(self.poll_seconds)
                continue
            try:
                self._process(task)
            except Exception as exc:
                self.store.update_task(
                    task["id"],
                    status="failed",
                    progress=100,
                    error=str(exc),
                    message=f"Failed: {exc}",
                )

    def _process(self, task: dict) -> None:
        require_ffmpeg()
        storage_client = storage.Client()
        task_id = task["id"]
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            self.store.update_task(task_id, progress=15, message="Downloading source")
            video_path = download_source(storage_client, task["source_type"], task["source_value"], temp)

            stem = safe_stem(task["source_value"])
            mp3_path = temp / f"{stem}.mp3"
            self.store.update_task(task_id, progress=35, message="Converting audio to MP3")
            convert_to_mp3(video_path, mp3_path)

            mp3_uri = gcs.GcsUri.parse(task["audio_prefix"]).join(f"{stem}.mp3")
            gcs.upload(storage_client, mp3_path, mp3_uri, "audio/mpeg")
            self.store.update_task(task_id, progress=50, mp3_uri=mp3_uri, message="MP3 saved to GCS")

            if task["engine"] == "google_speech":
                self.store.update_task(task_id, progress=60, message="Transcribing with Google Speech-to-Text")
                transcript_result = transcribe_with_google(mp3_uri, task["language_code"])
            else:
                self.store.update_task(task_id, progress=60, message="Transcribing with Whisper")
                transcript_result = transcribe_with_whisper(mp3_path, task["engine"], task["language_code"])

            payload = {
                "task_id": task_id,
                "video_id": stem,
                "source_type": task["source_type"],
                "source_video_url": task["source_value"],
                "audio_url": mp3_uri,
                "engine": task["engine"],
                "language_code": task["language_code"],
                **transcript_result,
            }
            transcript_uri = gcs.GcsUri.parse(task["transcript_prefix"]).join(f"{stem}.json")
            text_uri = gcs.GcsUri.parse(task["transcript_prefix"]).join(f"{stem}.txt")
            self.store.update_task(task_id, progress=90, message="Saving transcript")
            gcs.upload_text(storage_client, json.dumps(payload, indent=2), transcript_uri, "application/json")
            gcs.upload_text(storage_client, payload["transcript"], text_uri, "text/plain")
            self.store.update_task(
                task_id,
                status="done",
                progress=100,
                transcript_uri=transcript_uri,
                text_uri=text_uri,
                message="Done",
            )
