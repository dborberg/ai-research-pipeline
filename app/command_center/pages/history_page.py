"""Browse, reopen, and download saved command-center reports."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from app.command_center.generation import STREAMLIT_OUTPUT_DIR
from app.command_center.history import list_saved_reports, saved_report_metadata_line
from app.command_center.pages.jobs import OPEN_SAVED_REPORT_KEY
from app.command_center.preview import render_report_preview, render_validation_summary


def render_saved_reports(output_dir: Path | None = None) -> None:
    directory = output_dir or STREAMLIT_OUTPUT_DIR
    st.subheader("Saved Reports")
    st.caption(f"Reports and matching prompts are stored in {directory}.")
    reports = list_saved_reports(directory)
    if not reports:
        st.info("No saved reports yet. Generate a sector or cross-sector report and it will appear here.")
        return

    labels = [report.label for report in reports]
    requested = st.session_state.pop(OPEN_SAVED_REPORT_KEY, None)
    if requested:
        wanted_name = Path(str(requested)).name
        for report in reports:
            if report.report_path.name == wanted_name or str(report.report_path) == str(requested):
                st.session_state["saved_report_choice"] = report.label
                break
    if st.session_state.get("saved_report_choice") not in labels:
        st.session_state["saved_report_choice"] = labels[0]
    selected_label = st.selectbox("Open a saved report", options=labels, key="saved_report_choice")
    selected = next(report for report in reports if report.label == selected_label)
    report_text = selected.report_path.read_text(encoding="utf-8", errors="replace")
    st.caption(f"Report file: {selected.report_path.name}")
    metadata_line = saved_report_metadata_line(selected)
    if metadata_line:
        st.caption(metadata_line)
    if selected.prompt_path is not None:
        st.caption(f"Prompt file: {selected.prompt_path.name}")
    render_validation_summary(selected.validation)
    render_report_preview(
        report_text,
        selected.output_format,
        selected.report_path.name,
        download_key=f"download_{selected.report_path.name}",
    )
    if selected.prompt_path is not None and selected.prompt_path.exists():
        prompt_text = selected.prompt_path.read_text(encoding="utf-8", errors="replace")
        with st.expander("Saved Prompt Package", expanded=False):
            st.code(prompt_text, language="markdown")
        st.download_button(
            "Download Prompt Package",
            data=prompt_text,
            file_name=selected.prompt_path.name,
            mime="text/markdown",
            key=f"download_prompt_{selected.prompt_path.name}",
        )
