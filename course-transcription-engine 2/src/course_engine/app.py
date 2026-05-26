from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.cloud import storage
from pydantic import BaseModel

from . import gcs
from .job_store import JobStore
from .models import ENGINES, SOURCE_TYPES, TaskRequest
from .sources import expand_folder_source
from .worker import QueueWorker


APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"
DATA_DIR = Path(os.getenv("COURSE_ENGINE_DATA_DIR", "/tmp/course-engine"))
DB_PATH = os.getenv("COURSE_ENGINE_DB", str(DATA_DIR / "tasks.sqlite3"))
RAW_UPLOAD_PREFIX = os.getenv("RAW_UPLOAD_PREFIX", "")
DEFAULT_AUDIO_PREFIX = os.getenv("DEFAULT_AUDIO_PREFIX", "")
DEFAULT_TRANSCRIPT_PREFIX = os.getenv("DEFAULT_TRANSCRIPT_PREFIX", "")

app = FastAPI(title="Transcription Course Engine")
store = JobStore(DB_PATH)
worker = QueueWorker(store)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class CreateTasksPayload(BaseModel):
    source_type: str
    source_values: list[str]
    engine: str
    transcript_prefix: str
    audio_prefix: str
    language_code: str = "en-IN"
    save_mp3: bool = True


@app.on_event("startup")
def startup() -> None:
    worker.start()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
def config() -> dict:
    return {
        "engines": ENGINES,
        "source_types": SOURCE_TYPES,
        "defaults": {
            "raw_upload_prefix": RAW_UPLOAD_PREFIX,
            "audio_prefix": DEFAULT_AUDIO_PREFIX,
            "transcript_prefix": DEFAULT_TRANSCRIPT_PREFIX,
        },
    }


@app.post("/api/tasks")
def create_tasks(payload: CreateTasksPayload) -> dict:
    if payload.engine not in ENGINES:
        raise HTTPException(status_code=400, detail="Unsupported engine")
    if not payload.transcript_prefix.startswith("gs://") or not payload.audio_prefix.startswith("gs://"):
        raise HTTPException(status_code=400, detail="Save locations must be GCS prefixes.")

    task_ids = []
    for source_value in payload.source_values:
        if not source_value.strip():
            continue
        storage_client = storage.Client() if payload.source_type == "gcs_folder" else None
        try:
            expanded = expand_folder_source(storage_client, payload.source_type, source_value.strip())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        for source_type, value in expanded:
            task_ids.append(
                store.create_task(
                    TaskRequest(
                        source_type=source_type,
                        source_value=value,
                        engine=payload.engine,
                        transcript_prefix=payload.transcript_prefix,
                        audio_prefix=payload.audio_prefix,
                        language_code=payload.language_code,
                        save_mp3=payload.save_mp3,
                    )
                )
            )
    return {"task_ids": task_ids}


@app.post("/api/uploads")
async def upload_tasks(
    files: Annotated[list[UploadFile], File()],
    engine: Annotated[str, Form()],
    transcript_prefix: Annotated[str, Form()],
    audio_prefix: Annotated[str, Form()],
    language_code: Annotated[str, Form()] = "en-IN",
    save_mp3: Annotated[bool, Form()] = True,
) -> dict:
    if not RAW_UPLOAD_PREFIX:
        raise HTTPException(status_code=400, detail="Set RAW_UPLOAD_PREFIX to enable uploads.")
    if engine not in ENGINES:
        raise HTTPException(status_code=400, detail="Unsupported engine")

    storage_client = storage.Client()
    task_ids = []
    upload_prefix = gcs.GcsUri.parse(RAW_UPLOAD_PREFIX)
    for upload in files:
        safe_name = Path(upload.filename or "uploaded-video").name
        target_uri = upload_prefix.join(safe_name)
        parsed = gcs.GcsUri.parse(target_uri)
        blob = storage_client.bucket(parsed.bucket).blob(parsed.blob)
        blob.upload_from_file(upload.file, content_type=upload.content_type)
        task_ids.append(
            store.create_task(
                TaskRequest(
                    source_type="upload",
                    source_value=target_uri,
                    engine=engine,
                    transcript_prefix=transcript_prefix,
                    audio_prefix=audio_prefix,
                    language_code=language_code,
                    save_mp3=save_mp3,
                )
            )
        )
    return {"task_ids": task_ids}


@app.get("/api/tasks")
def list_tasks() -> dict:
    return {"counts": store.counts(), "tasks": store.list_tasks()}


@app.get("/api/tasks/{task_id}")
def get_task(task_id: str) -> dict:
    task = store.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.post("/api/tasks/{task_id}/retry")
def retry_task(task_id: str) -> dict:
    try:
        store.retry(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Task not found") from None
    return {"ok": True}
