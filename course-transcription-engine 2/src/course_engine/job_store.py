from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import TaskRequest


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                create table if not exists tasks (
                    id text primary key,
                    created_at text not null,
                    updated_at text not null,
                    status text not null,
                    progress integer not null,
                    source_type text not null,
                    source_value text not null,
                    engine text not null,
                    transcript_prefix text not null,
                    audio_prefix text not null,
                    language_code text not null,
                    save_mp3 integer not null,
                    message text not null default '',
                    transcript_uri text,
                    text_uri text,
                    mp3_uri text,
                    error text
                )
                """
            )
            conn.execute(
                """
                create table if not exists task_events (
                    id integer primary key autoincrement,
                    task_id text not null,
                    created_at text not null,
                    message text not null
                )
                """
            )

    def create_task(self, request: TaskRequest) -> str:
        task_id = uuid.uuid4().hex
        now = utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                insert into tasks (
                    id, created_at, updated_at, status, progress, source_type, source_value,
                    engine, transcript_prefix, audio_prefix, language_code, save_mp3, message
                ) values (?, ?, ?, 'queued', 0, ?, ?, ?, ?, ?, ?, ?, 'Waiting')
                """,
                (
                    task_id,
                    now,
                    now,
                    request.source_type,
                    request.source_value,
                    request.engine,
                    request.transcript_prefix,
                    request.audio_prefix,
                    request.language_code,
                    int(request.save_mp3),
                ),
            )
            conn.execute(
                "insert into task_events (task_id, created_at, message) values (?, ?, ?)",
                (task_id, now, "Task queued"),
            )
        return task_id

    def next_queued(self) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "select * from tasks where status = 'queued' order by created_at limit 1"
            ).fetchone()
            if row is None:
                return None
            now = utc_now()
            conn.execute(
                "update tasks set status = 'running', progress = 5, updated_at = ?, message = ? where id = ?",
                (now, "Starting", row["id"]),
            )
            conn.execute(
                "insert into task_events (task_id, created_at, message) values (?, ?, ?)",
                (row["id"], now, "Task started"),
            )
            updated = conn.execute("select * from tasks where id = ?", (row["id"],)).fetchone()
            return dict(updated)

    def update_task(self, task_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utc_now()
        columns = ", ".join(f"{key} = ?" for key in fields)
        values = list(fields.values())
        values.append(task_id)
        with self._lock, self._connect() as conn:
            conn.execute(f"update tasks set {columns} where id = ?", values)
            if "message" in fields:
                conn.execute(
                    "insert into task_events (task_id, created_at, message) values (?, ?, ?)",
                    (task_id, fields["updated_at"], str(fields["message"])),
                )

    def list_tasks(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "select * from tasks order by created_at desc limit ?", (limit,)
            ).fetchall()
            return [dict(row) for row in rows]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("select * from tasks where id = ?", (task_id,)).fetchone()
            if row is None:
                return None
            task = dict(row)
            events = conn.execute(
                "select created_at, message from task_events where task_id = ? order by id",
                (task_id,),
            ).fetchall()
            task["events"] = [dict(event) for event in events]
            return task

    def counts(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute("select status, count(*) count from tasks group by status").fetchall()
            return {row["status"]: row["count"] for row in rows}

    def retry(self, task_id: str) -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute("select * from tasks where id = ?", (task_id,)).fetchone()
            if row is None:
                raise KeyError(task_id)
            now = utc_now()
            conn.execute(
                """
                update tasks set status = 'queued', progress = 0, updated_at = ?, error = null,
                message = 'Queued for retry' where id = ?
                """,
                (now, task_id),
            )
            conn.execute(
                "insert into task_events (task_id, created_at, message) values (?, ?, ?)",
                (task_id, now, "Queued for retry"),
            )

    def export_json(self) -> str:
        return json.dumps(self.list_tasks(limit=1000), indent=2)
