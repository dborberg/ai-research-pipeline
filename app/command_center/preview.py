"""Shared report preview and download controls."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components


def render_report_preview(report: str, output_format: str, download_name: str, download_key: str) -> None:
    if output_format == "html":
        components.html(report, height=900, scrolling=True)
        mime_type = "text/html"
    else:
        st.markdown(report)
        mime_type = "text/markdown"
    st.download_button(
        "Download Generated Report",
        data=report,
        file_name=download_name,
        mime=mime_type,
        key=download_key,
    )


def render_validation_summary(validation: dict | None) -> None:
    if not validation:
        return
    notes = validation.get("notes") or []
    missing = validation.get("missing_headings") or []
    if not notes and not missing:
        st.caption("Citation check: no uncited figures, quotations, or citations were removed.")
        return
    with st.expander("Citation check", expanded=True):
        for note in notes:
            st.write(note)
        for heading in missing:
            st.write(f"Missing required heading: {heading}")
        removed_figures = validation.get("removed_figures") or []
        removed_quotations = validation.get("removed_quotations") or []
        removed_citations = validation.get("removed_citations") or []
        if removed_figures or removed_quotations or removed_citations:
            st.caption("Removed text is listed here for review. It is not part of the saved report.")
            for item in removed_figures:
                st.write(f"Uncited figure: {item}")
            for item in removed_quotations:
                st.write(f"Uncited quotation: {item}")
            for item in removed_citations:
                st.write(f"Unsupported citation: {item}")
