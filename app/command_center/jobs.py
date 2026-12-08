"""Background report jobs persisted in SQLite and run by a detached worker.

Streamlit only enqueues a job and returns. A separate Python process, started
in its own session, performs the Grok call and writes the finished report into
the Saved Reports directory. Job rows live in ``data/jobs/jobs.sqlite``. Worker
process ids live in ``logs/workers/<job-id>.pid`` so the stop script can end
them with the Streamlit server.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "data" / "jobs" / "jobs.sqlite"
DEFAULT_WORKER_PID_DIR = REPO_ROOT / "logs" / "workers"

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
ACTIVE_STATUSES = {STATUS_QUEUED, STATUS_RUNNING}

KIND_SECTOR = "sector"
KIND_CROSS_SECTOR = "cross_sector"
KIND_WEEKLY_REPLAY = "weekly_replay"

STALE_JOB_ERROR = "The worker process exited before this job finished."


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_job_id() -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def pid_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def default_db_path() -> Path:
    override = (os.getenv("AI_SIGNAL_JOBS_DB") or "").strip()
    if override:
        return Path(override)
    return DEFAULT_DB_PATH


def default_worker_pid_dir() -> Path:
    return DEFAULT_WORKER_PID_DIR


def worker_pid_path(job_id: str, pid_dir: Path | None = None) -> Path:
    return (pid_dir or default_worker_pid_dir()) / f"{job_id}.pid"


def write_worker_pid(job_id: str, pid: int, pid_dir: Path | None = None) -> Path:
    path = worker_pid_path(job_id, pid_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(pid), encoding="utf-8")
    return path


def clear_worker_pid(job_id: str, pid_dir: Path | None = None) -> None:
    try:
        worker_pid_path(job_id, pid_dir).unlink()
    except FileNotFoundError:
        return


@dataclass
class JobRecord:
    id: str
    kind: str
    status: str
    label: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    parameters: dict[str, Any]
    error: str | None
    result_path: str | None
    prompt_path: str | None
    worker_pid: int | None
    email_error: str | None
    progress: str | None
    result_detail: dict[str, Any] | None
    updated_at: str

    @property
    def active(self) -> bool:
        return self.status in ACTIVE_STATUSES


def _loads_dict(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _record_from_row(row: sqlite3.Row) -> JobRecord:
    detail = _loads_dict(row["result_detail_json"])
    parameters = _loads_dict(row["parameters_json"]) or {}
    return JobRecord(
        id=row["id"],
        kind=row["kind"],
        status=row["status"],
        label=row["label"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        parameters=parameters,
        error=row["error"],
        result_path=row["result_path"],
        prompt_path=row["prompt_path"],
        worker_pid=row["worker_pid"],
        email_error=row["email_error"],
        progress=row["progress"],
        result_detail=detail,
        updated_at=row["updated_at"],
    )


class JobStore:
    def __init__(self, db_path: Path | None = None):
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    label TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    parameters_json TEXT NOT NULL,
                    error TEXT,
                    result_path TEXT,
                    prompt_path TEXT,
                    worker_pid INTEGER,
                    email_error TEXT,
                    progress TEXT,
                    result_detail_json TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def create(self, *, kind: str, label: str, parameters: dict[str, Any], job_id: str | None = None) -> JobRecord:
        now = _now()
        job_id = job_id or new_job_id()
        payload = json.dumps(parameters, sort_keys=True)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, kind, status, label, created_at, parameters_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, kind, STATUS_QUEUED, label, now, payload, now),
            )
        created = self.get(job_id)
        if created is None:
            raise RuntimeError(f"Could not read job {job_id} after creating it.")
        return created

    def get(self, job_id: str) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return _record_from_row(row)

    def list_recent(self, limit: int = 15) -> list[JobRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, id DESC LIMIT ?",
                (max(1, limit),),
            ).fetchall()
        return [_record_from_row(row) for row in rows]

    def set_worker_pid(self, job_id: str, pid: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET worker_pid = ?, updated_at = ? WHERE id = ?",
                (pid, _now(), job_id),
            )

    def mark_running(self, job_id: str, pid: int) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET status = ?, started_at = COALESCE(started_at, ?), worker_pid = ?, updated_at = ?
                WHERE id = ? AND status IN (?, ?)
                """,
                (STATUS_RUNNING, now, pid, now, job_id, STATUS_QUEUED, STATUS_RUNNING),
            )

    def update_progress(self, job_id: str, message: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs SET progress = ?, updated_at = ?
                WHERE id = ? AND status = ?
                """,
                (message, _now(), job_id, STATUS_RUNNING),
            )

    def mark_done(
        self,
        job_id: str,
        *,
        result_path: str | None,
        prompt_path: str | None,
        email_error: str | None,
        result_detail: dict[str, Any] | None,
    ) -> None:
        now = _now()
        detail = json.dumps(result_detail, sort_keys=True) if result_detail else None
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET status = ?, finished_at = ?, result_path = ?, prompt_path = ?,
                    email_error = ?, result_detail_json = ?, progress = ?, error = NULL,
                    updated_at = ?
                WHERE id = ? AND status NOT IN (?, ?)
                """,
                (
                    STATUS_DONE,
                    now,
                    result_path,
                    prompt_path,
                    email_error,
                    detail,
                    "Finished",
                    now,
                    job_id,
                    STATUS_DONE,
                    STATUS_FAILED,
                ),
            )

    def mark_failed(self, job_id: str, error: str) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET status = ?, finished_at = COALESCE(finished_at, ?), error = ?, updated_at = ?
                WHERE id = ? AND status NOT IN (?, ?)
                """,
                (STATUS_FAILED, now, error, now, job_id, STATUS_DONE, STATUS_FAILED),
            )

    def recover_stale(self) -> list[str]:
        """Mark queued or running jobs failed when their worker process is gone.

        Queued jobs with no pid yet are left alone so a job can be created and
        then handed to a worker. A running job with no pid, or any active job
        whose recorded pid is not alive, is marked failed.
        """
        failed: list[str] = []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE status IN (?, ?)",
                (STATUS_QUEUED, STATUS_RUNNING),
            ).fetchall()
        for job in (_record_from_row(row) for row in rows):
            if job.status == STATUS_RUNNING:
                stale = job.worker_pid is None or not pid_alive(job.worker_pid)
            elif job.status == STATUS_QUEUED and job.worker_pid is not None:
                stale = not pid_alive(job.worker_pid)
            else:
                stale = False
            if not stale:
                continue
            current = self.get(job.id)
            if current is None or current.status != job.status:
                continue
            if current.status == STATUS_RUNNING and current.worker_pid and pid_alive(current.worker_pid):
                continue
            if current.status == STATUS_QUEUED and current.worker_pid and pid_alive(current.worker_pid):
                continue
            self.mark_failed(current.id, STALE_JOB_ERROR)
            clear_worker_pid(current.id)
            failed.append(current.id)
        return failed


_default_store: JobStore | None = None


def get_default_store() -> JobStore:
    global _default_store
    path = default_db_path()
    if _default_store is None or _default_store.db_path != path:
        _default_store = JobStore(path)
    return _default_store


def recover_stale_jobs(store: JobStore | None = None) -> list[str]:
    return (store or get_default_store()).recover_stale()


def list_recent_jobs(limit: int = 15, store: JobStore | None = None) -> list[JobRecord]:
    return (store or get_default_store()).list_recent(limit)


def spawn_worker(job_id: str, *, db_path: Path, pid_dir: Path | None = None) -> int:
    """Launch the worker in a new session so it outlives the Streamlit script run."""
    directory = pid_dir or default_worker_pid_dir()
    directory.mkdir(parents=True, exist_ok=True)
    if directory.name == "workers":
        log_path = directory.parent / f"job_{job_id}.log"
    else:
        log_path = directory / f"{job_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "app.command_center.job_worker",
        job_id,
        "--db",
        str(db_path),
        "--pid-dir",
        str(directory),
    ]
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    with open(log_path, "ab") as log_handle:
        process = subprocess.Popen(
            command,
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env,
        )
    write_worker_pid(job_id, process.pid, directory)
    return process.pid


def enqueue_job(
    kind: str,
    label: str,
    parameters: dict[str, Any],
    *,
    store: JobStore | None = None,
    pid_dir: Path | None = None,
    start_worker: bool = True,
) -> JobRecord:
    job_store = store or get_default_store()
    job = job_store.create(kind=kind, label=label, parameters=parameters)
    if not start_worker:
        return job
    try:
        pid = spawn_worker(job.id, db_path=job_store.db_path, pid_dir=pid_dir)
    except Exception as exc:
        job_store.mark_failed(job.id, f"Could not start the report worker: {exc}")
        failed = job_store.get(job.id)
        if failed is not None:
            return failed
        raise
    job_store.set_worker_pid(job.id, pid)
    refreshed = job_store.get(job.id)
    if refreshed is None:
        raise RuntimeError(f"Job {job.id} disappeared after it was queued.")
    return refreshed


def enqueue_sector_report(parameters: dict[str, Any], **kwargs: Any) -> JobRecord:
    sector = str(parameters.get("sector_key") or "sector").replace("_", " ")
    mode = str(parameters.get("report_mode") or "report").replace("_", " ")
    return enqueue_job(KIND_SECTOR, f"{sector} · {mode}", parameters, **kwargs)


def enqueue_cross_sector_report(parameters: dict[str, Any], **kwargs: Any) -> JobRecord:
    theme = str(parameters.get("broad_theme") or "cross-sector").strip()
    return enqueue_job(KIND_CROSS_SECTOR, f"Cross-sector · {theme}", parameters, **kwargs)


def enqueue_weekly_replay(week_ending: str, *, debug_weekly_scoring: bool, **kwargs: Any) -> JobRecord:
    return enqueue_job(
        KIND_WEEKLY_REPLAY,
        f"Weekly replay {week_ending}",
        {
            "week_ending": week_ending,
            "debug_weekly_scoring": bool(debug_weekly_scoring),
        },
        **kwargs,
    )
