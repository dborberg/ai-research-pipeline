"""Weekly replay launcher."""

from __future__ import annotations

import streamlit as st

from app.command_center.constants import API_KEY_MISSING_MESSAGE
from app.command_center.jobs import enqueue_weekly_replay
from app.command_center.secrets import explain_generation_failure
from app.reporting import get_latest_completed_friday


def render_weekly_replay_launcher(api_key: str) -> None:
    st.subheader("Weekly Replay Launcher")
    st.caption("Replay 7 Daily Riffs plus Weekly Riffs and Weekly Motifs for a chosen Friday week-ending date. Outputs are written under outputs/replay.")

    default_week_ending = get_latest_completed_friday()
    with st.form("weekly_replay_launcher_form"):
        replay_week_ending = st.date_input("Friday Week Ending", value=default_week_ending)
        debug_weekly_scoring = st.checkbox("Include internal weekly scoring table", value=False)
        submit = st.form_submit_button("Replay Weekly Reports")

    if not submit:
        return
    if replay_week_ending.weekday() != 4:
        st.error("Choose a Friday date for the weekly replay.")
        return
    if not api_key:
        st.error(API_KEY_MISSING_MESSAGE)
        return

    try:
        job = enqueue_weekly_replay(
            replay_week_ending.isoformat(),
            debug_weekly_scoring=bool(debug_weekly_scoring),
        )
    except Exception as exc:
        st.error(explain_generation_failure(exc))
        return
    if job.status == "failed":
        st.error(job.error or "Could not start the weekly replay.")
        return
    st.success(
        "Weekly replay is running in the background. "
        "You can leave this tab. Open the finished replay from Report jobs."
    )
    st.caption(f"Job {job.id}")
