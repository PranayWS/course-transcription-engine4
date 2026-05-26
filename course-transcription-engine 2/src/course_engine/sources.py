from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import requests
from google.cloud import storage

from . import gcs


def filename_from_url(url: str, fallback: str = "video") -> str:
    parsed = urlparse(url)
    name = Path(unquote(parsed.path)).name
    return name or fallback


def google_drive_file_id(url: str) -> str | None:
    patterns = [
        r"/file/d/([^/]+)",
        r"[?&]id=([^&]+)",
        r"/d/([^/]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def google_drive_folder_id(url: str) -> str | None:
    match = re.search(r"/folders/([^/?]+)", url)
    if match:
        return match.group(1)
    query_id = parse_qs(urlparse(url).query).get("id")
    return query_id[0] if query_id else None


def download_http(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)


def download_source(storage_client: storage.Client, source_type: str, source_value: str, target_dir: Path) -> Path:
    if source_type in {"gcs", "upload"}:
        name = Path(gcs.GcsUri.parse(source_value).blob).name
        target = target_dir / name
        gcs.download(storage_client, source_value, target)
        return target

    if source_type == "google_drive":
        file_id = google_drive_file_id(source_value)
        if not file_id:
            raise ValueError("Could not find a Google Drive file id in the link.")
        target = target_dir / f"google-drive-{file_id}.mp4"
        download_http(f"https://drive.google.com/uc?export=download&id={file_id}", target)
        return target

    if source_type in {"r2", "public_url"}:
        target = target_dir / filename_from_url(source_value, "r2-video")
        download_http(source_value, target)
        return target

    if source_type.startswith("http"):
        target = target_dir / filename_from_url(source_value, "remote-video")
        download_http(source_value, target)
        return target

    raise ValueError(f"Unsupported source type: {source_type}")


def expand_folder_source(storage_client: storage.Client | None, source_type: str, source_value: str) -> list[tuple[str, str]]:
    if source_type == "gcs_folder":
        if storage_client is None:
            raise ValueError("A Google Cloud Storage client is required for GCS folders.")
        return [("gcs", uri) for uri in gcs.list_video_uris(storage_client, source_value)]

    if source_type == "google_drive_folder":
        api_key = os.getenv("GOOGLE_DRIVE_API_KEY")
        folder_id = google_drive_folder_id(source_value)
        if not api_key:
            raise ValueError("Set GOOGLE_DRIVE_API_KEY to import public Google Drive folders.")
        if not folder_id:
            raise ValueError("Could not find a Google Drive folder id in the link.")
        query = f"'{folder_id}' in parents and trashed = false"
        response = requests.get(
            "https://www.googleapis.com/drive/v3/files",
            params={"key": api_key, "q": query, "fields": "files(id,name,mimeType)"},
            timeout=30,
        )
        response.raise_for_status()
        files = response.json().get("files", [])
        return [
            ("google_drive", f"https://drive.google.com/file/d/{item['id']}/view")
            for item in files
            if item.get("mimeType", "").startswith("video/")
        ]

    return [(source_type, source_value)]
