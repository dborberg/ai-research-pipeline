"""Report jobs panel. Refreshes on its own while a job is still running."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import streamlit as st

from app.command_center.constants import WORKSPACE_OPTIONS
from app.command_center.jobs import (
    ACTIVE_STATUSES,
    KIND_WEEKLY_REPLAY,
    REPO_ROOT,
    JobRecord,
    list_recent_jobs,
    recover_stale_jobs,
)


PENDING_WORKSPACE_KEY = "pending_workspace_view"
OPEN_SAVED_REPORT_KEY = "open_saved_report"
SAVED_REPORTS_WORKSPACE = "Saved Reports"


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except (OSError, ValueError):
        return path.name


def _short_time(value: str | None) -> str:
    if not value:
        return ""
    return value.replace("T", " ")[:16]


_STATUS_LABELS = {
    "queued": "Queued",
    "running": "Running",
    "done": "Done",
    "failed": "Failed",
}
_STATUS_COLORS = {
    "queued": "#92400e",
    "running": "#1d4ed8",
    "done": "#047857",
    "failed": "#b91c1c",
}


def _status_label(status: str) -> str:
    color = _STATUS_COLORS.get(status, "#111827")
    label = _STATUS_LABELS.get(status, status)
    return f"<span style='color:{color};font-weight:600'>{label}</span>"


def apply_pending_workspace() -> None:
    """Apply a queued workspace change before the workspace radio is created.

    Streamlit rejects writes to ``workspace_view`` after that radio exists.
    Open report only records the destination; ``main`` applies it first.
    """
    pending = st.session_state.pop(PENDING_WORKSPACE_KEY, None)
    if isinstance(pending, str) and pending in WORKSPACE_OPTIONS:
        st.session_state["workspace_view"] = pending


def _queue_open_saved_report(result_path: str) -> None:
    st.session_state[PENDING_WORKSPACE_KEY] = SAVED_REPORTS_WORKSPACE
    st.session_state[OPEN_SAVED_REPORT_KEY] = result_path


def _reveal_replay(job_id: str) -> None:
    st.session_state[f"reveal_job_{job_id}"] = True


def _render_replay_detail(job: JobRecord) -> None:
    detail = job.result_detail or {}
    if job.result_path:
        st.caption(f"Replay folder: {_display_path(Path(job.result_path))}")
    for label, key in (
        ("Daily output", "daily_output_dir"),
        ("Weekly output", "weekly_output_dir"),
        ("Source context", "source_context_path"),
        ("Curated event context", "curated_event_context_path"),
    ):
        value = detail.get(key)
        if value:
            st.caption(f"{label}: {_display_path(Path(str(value)))}")
    for title, key in (
        ("Replayed Weekly Riffs", "wholesaler_path"),
        ("Replayed Weekly Motifs", "thematic_path"),
    ):
        raw_path = detail.get(key)
        if not raw_path:
            continue
        path = Path(str(raw_path))
        if not path.exists():
            continue
        with st.expander(title, expanded=False):
            st.text(path.read_text(encoding="utf-8", errors="replace"))


def _render_job(job: JobRecord) -> None:
    with st.container(border=True):
        title, status, when = st.columns([3.4, 1.1, 1.6])
        title.markdown(f"**{job.label}**")
        status.markdown(_status_label(job.status), unsafe_allow_html=True)
        when.caption(_short_time(job.finished_at or job.started_at or job.created_at))
        if job.status == "running" and job.progress:
            st.caption(job.progress)
        elif job.status == "queued":
            st.caption("Waiting for the worker to start.")
        if job.status == "failed" and job.error:
            st.caption(job.error)
        if job.email_error:
            st.caption(f"Saved locally. Email was not sent: {job.email_error}")
        if job.status != "done":
            return
        if job.kind == KIND_WEEKLY_REPLAY:
            st.caption(_display_path(Path(job.result_path)) if job.result_path else "Replay finished.")
            st.button(
                "Open replay",
                key=f"open_job_{job.id}",
                on_click=_reveal_replay,
                args=(job.id,),
            )
            if st.session_state.get(f"reveal_job_{job.id}"):
                _render_replay_detail(job)
            return
        report_path = Path(job.result_path) if job.result_path else None
        if report_path is None:
            st.caption("The job finished without a report path.")
            return
        st.caption(_display_path(report_path))
        if not report_path.exists():
            st.caption("The report file is no longer in Saved Reports.")
            return
        if st.button(
            "Open report",
            key=f"open_job_{job.id}",
            on_click=_queue_open_saved_report,
            args=(str(report_path),),
        ):
            # The click may have rerun only this fragment. A full rerun lets
            # main() apply the queued workspace before the radio is created.
            st.rerun(scope="app")


def _render_job_list(jobs: list[JobRecord]) -> None:
    if not jobs:
        st.info("No report jobs yet. Generate a report or replay a week and it will show up here.")
        return
    for job in jobs:
        _render_job(job)


def _jobs_are_active(jobs: list[JobRecord]) -> bool:
    return any(job.status in ACTIVE_STATUSES for job in jobs)


@st.fragment(run_every=timedelta(seconds=3))
def _poll_report_jobs() -> None:
    recover_stale_jobs()
    jobs = list_recent_jobs()
    _render_job_list(jobs)
    if not _jobs_are_active(jobs):
        st.rerun(scope="app")


def render_report_jobs_panel() -> None:
    st.subheader("Report jobs")
    st.caption(
        "Generation runs in its own process, so closing this tab does not stop it. "
        "Reopen the app and the same jobs are still listed here. "
        "Finished sector reports are also under Saved Reports."
    )
    try:
        recover_stale_jobs()
        jobs = list_recent_jobs()
    except Exception as exc:
        st.error(f"Unable to read report jobs: {exc}")
        return
    if _jobs_are_active(jobs):
        _poll_report_jobs()
        return
    _render_job_list(jobs)
