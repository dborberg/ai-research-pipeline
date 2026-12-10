"""AI Signal Command Center entrypoint."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from streamlit_autorefresh import st_autorefresh

from app.command_center.clusters import get_db_version
from app.command_center.constants import API_KEY_MISSING_MESSAGE, API_KEY_READY_MESSAGE, WORKSPACE_OPTIONS
from app.command_center.pages.dashboard import render_signal_dashboard
from app.command_center.pages.history_page import render_saved_reports
from app.command_center.pages.jobs import apply_pending_workspace, render_report_jobs_panel
from app.command_center.pages.replay import render_weekly_replay_launcher
from app.command_center.pages.sector import render_sector_report_launcher
from app.command_center.secrets import resolve_api_key
from app.command_center.ui_state import restore_widget_value, save_ui_state


REPO_ROOT = Path(__file__).resolve().parents[2]
STATE_PATH = REPO_ROOT / "data" / "streamlit_ui_state.json"


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
          .block-container { padding-top: 1.2rem; }
          div[data-testid="stMetric"] {
            background: #f8fafc;
            border: 1px solid #e5e7eb;
            padding: 0.55rem 0.75rem;
            border-radius: 8px;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_key_status(api_key: str) -> None:
    if api_key:
        st.caption(API_KEY_READY_MESSAGE)
        return
    st.error(API_KEY_MISSING_MESSAGE)


def main() -> None:
    st.set_page_config(page_title="AI Signal Dashboard", layout="wide")
    load_dotenv(REPO_ROOT / ".env", override=False)
    _inject_styles()
    if os.getenv("AI_SIGNAL_DISABLE_AUTOREFRESH") != "1":
        try:
            st_autorefresh(interval=300000, key="auto-refresh")
        except Exception:
            pass

    st.title("AI Signal Command Center")
    st.caption("Weekly AI signal detection, thematic momentum, and sector report generation")
    api_key = resolve_api_key()
    _render_key_status(api_key)

    apply_pending_workspace()
    restore_widget_value(STATE_PATH, "workspace_view", WORKSPACE_OPTIONS[0], WORKSPACE_OPTIONS)
    view = st.radio("Workspace", options=WORKSPACE_OPTIONS, horizontal=True, key="workspace_view")
    save_ui_state(STATE_PATH, {"workspace_view": view})
    render_report_jobs_panel()

    if view == "Sector Report Launcher":
        render_sector_report_launcher(api_key, STATE_PATH)
        return
    if view == "Weekly Replay Launcher":
        render_weekly_replay_launcher(api_key)
        return
    if view == "Saved Reports":
        render_saved_reports()
        return

    try:
        db_version = get_db_version()
    except Exception as exc:
        st.error(f"Unable to load cluster data: {exc}")
        st.stop()
    render_signal_dashboard(api_key, STATE_PATH, db_version)
