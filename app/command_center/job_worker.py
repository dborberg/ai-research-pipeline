"""Run one persisted report job outside the Streamlit session.

Launch with:

    python -m app.command_center.job_worker <job-id> --db data/jobs/jobs.sqlite
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.command_center.jobs import (
    KIND_CROSS_SECTOR,
    KIND_SECTOR,
    KIND_WEEKLY_REPLAY,
    STATUS_DONE,
    STATUS_FAILED,
    JobRecord,
    JobStore,
    clear_worker_pid,
    default_db_path,
    default_worker_pid_dir,
    write_worker_pid,
)
from app.command_center.notifications import notify
from app.command_center.secrets import explain_generation_failure, resolve_api_key


REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class JobOutcome:
    result_path: str | None = None
    prompt_path: str | None = None
    email_error: str | None = None
    result_detail: dict[str, Any] | None = None


def _require(parameters: dict[str, Any], *keys: str) -> None:
    missing = [key for key in keys if parameters.get(key) in (None, "")]
    if missing:
        raise RuntimeError("Job is missing parameters: " + ", ".join(missing))


def _progress(store: JobStore, job_id: str, message: str) -> None:
    store.update_progress(job_id, message)


def _run_sector(store: JobStore, job: JobRecord) -> JobOutcome:
    from app.command_center.generation import email_sector_report, generate_sector_report_package

    parameters = job.parameters
    _require(
        parameters,
        "sector_key",
        "industry_focus_key",
        "report_mode",
        "audience",
        "time_horizon",
        "output_format",
    )
    result = generate_sector_report_package(
        api_key=resolve_api_key(),
        sector_key=str(parameters["sector_key"]),
        industry_focus_key=str(parameters["industry_focus_key"]),
        report_mode=str(parameters["report_mode"]),
        audience=str(parameters["audience"]),
        time_horizon=str(parameters["time_horizon"]),
        style_notes=str(parameters.get("style_notes") or ""),
        theme=str(parameters.get("theme") or ""),
        user_special_instructions=str(parameters.get("user_special_instructions") or ""),
        model=str(parameters.get("model") or ""),
        output_format=str(parameters["output_format"]),
        ambition=str(parameters.get("ambition") or ""),
        on_progress=lambda message: _progress(store, job.id, message),
    )
    email_error = None
    if parameters.get("send_email") and parameters.get("output_format") == "html":
        try:
            email_sector_report(str(parameters["sector_key"]), str(result["report"]))
        except Exception as exc:
            email_error = str(exc)
    return JobOutcome(
        result_path=str(result["report_path"]),
        prompt_path=str(result["prompt_path"]),
        email_error=email_error,
    )


def _run_cross_sector(store: JobStore, job: JobRecord) -> JobOutcome:
    from app.command_center.generation import email_cross_sector_report, generate_cross_sector_report_package

    parameters = job.parameters
    _require(parameters, "broad_theme", "output_format")
    result = generate_cross_sector_report_package(
        api_key=resolve_api_key(),
        broad_theme=str(parameters["broad_theme"]),
        optional_subtheme=str(parameters.get("optional_subtheme") or ""),
        ai_lens=str(parameters.get("ai_lens") or ""),
        report_mode=str(parameters.get("report_mode") or ""),
        time_horizon=str(parameters.get("time_horizon") or ""),
        audience=str(parameters.get("audience") or ""),
        include_small_cap_relevance=bool(parameters.get("include_small_cap_relevance")),
        source_material=str(parameters.get("source_material") or ""),
        model=str(parameters.get("model") or ""),
        output_format=str(parameters["output_format"]),
        on_progress=lambda message: _progress(store, job.id, message),
    )
    email_error = None
    if parameters.get("send_email") and parameters.get("output_format") == "html":
        try:
            email_cross_sector_report(
                str(parameters["broad_theme"]),
                str(result.get("report_mode") or parameters.get("report_mode") or ""),
                str(result["report"]),
            )
        except Exception as exc:
            email_error = str(exc)
    return JobOutcome(
        result_path=str(result["report_path"]),
        prompt_path=str(result["prompt_path"]),
        email_error=email_error,
    )


def _run_weekly_replay(store: JobStore, job: JobRecord) -> JobOutcome:
    from scripts.replay_weekly_reports import replay_weekly_reports

    parameters = job.parameters
    _require(parameters, "week_ending")
    _progress(store, job.id, "Replaying the selected week.")
    week_ending = date.fromisoformat(str(parameters["week_ending"]))
    output = replay_weekly_reports(
        week_ending,
        debug_weekly_scoring=bool(parameters.get("debug_weekly_scoring")),
    )
    detail = {key: str(value) for key, value in output.items()}
    return JobOutcome(result_path=str(output["replay_root"]), result_detail=detail)


def execute_job(store: JobStore, job: JobRecord) -> JobOutcome:
    if job.kind == KIND_SECTOR:
        return _run_sector(store, job)
    if job.kind == KIND_CROSS_SECTOR:
        return _run_cross_sector(store, job)
    if job.kind == KIND_WEEKLY_REPLAY:
        return _run_weekly_replay(store, job)
    raise RuntimeError(f"Unknown job kind: {job.kind}")


def run_job(store: JobStore, job_id: str, *, pid_dir: Path | None = None) -> JobRecord:
    job = store.get(job_id)
    if job is None:
        raise KeyError(job_id)
    if job.status in {STATUS_DONE, STATUS_FAILED}:
        return job

    directory = pid_dir or default_worker_pid_dir()
    store.mark_running(job_id, os.getpid())
    write_worker_pid(job_id, os.getpid(), directory)
    try:
        current = store.get(job_id)
        if current is None:
            raise KeyError(job_id)
        outcome = execute_job(store, current)
    except Exception as exc:
        store.mark_failed(job_id, explain_generation_failure(exc))
        clear_worker_pid(job_id, directory)
        finished = store.get(job_id)
        if finished is None:
            raise
        notify("AI Signal Command Center", f"{finished.label} failed")
        return finished

    store.mark_done(
        job_id,
        result_path=outcome.result_path,
        prompt_path=outcome.prompt_path,
        email_error=outcome.email_error,
        result_detail=outcome.result_detail,
    )
    clear_worker_pid(job_id, directory)
    finished = store.get(job_id)
    if finished is None:
        raise KeyError(job_id)
    notify("AI Signal Command Center", f"{finished.label} is ready")
    return finished


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one AI Signal report job.")
    parser.add_argument("job_id")
    parser.add_argument("--db", dest="db_path", default=None)
    parser.add_argument("--pid-dir", dest="pid_dir", default=None)
    args = parser.parse_args(argv)
    load_dotenv(REPO_ROOT / ".env", override=False)
    store = JobStore(Path(args.db_path) if args.db_path else default_db_path())
    pid_dir = Path(args.pid_dir) if args.pid_dir else default_worker_pid_dir()
    try:
        job = run_job(store, args.job_id, pid_dir=pid_dir)
    except KeyError:
        print(f"Unknown job {args.job_id}", file=sys.stderr)
        return 2
    return 0 if job.status == STATUS_DONE else 1


if __name__ == "__main__":
    raise SystemExit(main())
