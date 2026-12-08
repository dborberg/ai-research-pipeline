"""Weekly replay launcher."""

from __future__ import annotations

import streamlit as st

from app.command_center.constants import API_KEY_MISSING_MESSAGE
from app.reporting import get_latest_completed_friday
from scripts.replay_weekly_reports import replay_weekly_reports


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

    with st.status("Replaying Daily and Weekly reports...", expanded=True) as status:
        status.write("Reading the selected week and regenerating the daily and weekly outputs.")
        try:
            replay_output = replay_weekly_reports(
                replay_week_ending,
                debug_weekly_scoring=debug_weekly_scoring,
            )
        except Exception as exc:
            status.update(label="Weekly replay failed", state="error")
            st.error(f"Unable to replay the selected week: {exc}")
            return
        status.update(label="Weekly replay completed", state="complete")

    st.success("Weekly replay completed locally.")
    st.caption(f"Replay artifacts saved to {replay_output['replay_root']}")
    with st.expander("Replay Paths", expanded=False):
        st.write(str(replay_output["daily_output_dir"]))
        st.write(str(replay_output["weekly_output_dir"]))
        st.write(str(replay_output["source_context_path"]))
        st.write(str(replay_output["curated_event_context_path"]))

    wholesaler_path = replay_output["wholesaler_path"]
    thematic_path = replay_output["thematic_path"]
    if wholesaler_path.exists():
        with st.expander("Replayed Weekly Riffs", expanded=False):
            st.text(wholesaler_path.read_text(encoding="utf-8"))
    if thematic_path.exists():
        with st.expander("Replayed Weekly Motifs", expanded=False):
            st.text(thematic_path.read_text(encoding="utf-8"))
