"""Sector and cross-sector report launcher."""

from __future__ import annotations

import streamlit as st

from app.command_center.constants import (
    API_KEY_MISSING_MESSAGE,
    CROSS_SECTOR_AI_LENS_OPTIONS,
    CROSS_SECTOR_AUDIENCE_OPTIONS,
    CROSS_SECTOR_THEME_PRESETS,
    CROSS_SECTOR_TIME_HORIZON_OPTIONS,
    DEFAULT_AUDIENCE,
    default_time_horizon_for_mode,
)
from scripts.frontier_mode import DEFAULT_FRONTIER_AMBITION, FRONTIER_AMBITION_LEVELS, frontier_job_parameters
from app.command_center.jobs import enqueue_cross_sector_report, enqueue_sector_report
from app.command_center.secrets import explain_generation_failure
from app.command_center.ui_state import restore_widget_value, save_ui_state
from scripts.generate_sector_report import DEFAULT_MODEL
from scripts.render_prompt import get_cross_sector_report_mode_options, get_report_mode_options
from scripts.resolve_sector_focus import SECTOR_FOCUS_OPTIONS


def _sector_labels() -> dict[str, str]:
    return {
        sector_key: str(sector_config["label"])
        for sector_key, sector_config in SECTOR_FOCUS_OPTIONS.items()
    }


def _industry_options(sector_key: str) -> list[tuple[str, str]]:
    industries = SECTOR_FOCUS_OPTIONS[sector_key]["industries"]
    options = [("Balanced", "balanced")]
    options.extend(
        (str(industry_config["label"]), industry_key)
        for industry_key, industry_config in industries.items()
    )
    return options


def _apply_theme_preset() -> None:
    preset = st.session_state.get("cross_sector_theme_preset", "Custom")
    if preset != "Custom":
        st.session_state["cross_sector_broad_theme"] = preset


def _queue_result(job) -> None:
    if job.status == "failed":
        st.error(job.error or "Could not start the report worker.")
        return
    st.success(
        "Report generation is running in the background. "
        "You can leave this tab. The finished report appears under Report jobs and Saved Reports."
    )
    if job.parameters.get("send_email"):
        st.caption("HTML reports are still emailed when generation finishes.")
    st.caption(f"Job {job.id}")


def _render_cross_sector_form(api_key: str) -> None:
    cross_report_modes = get_cross_sector_report_mode_options()
    st.selectbox(
        "Theme preset",
        options=CROSS_SECTOR_THEME_PRESETS,
        key="cross_sector_theme_preset",
        on_change=_apply_theme_preset,
        help="Presets fill Broad Theme. Space Economy and the Gen AI scenarios are cross-sector reports.",
    )
    with st.form("cross_sector_report_launcher_form"):
        broad_theme = st.text_input(
            "Broad Theme",
            key="cross_sector_broad_theme",
            placeholder="Example: Space Economy, Defense Modernization, Power Grid Modernization, Robotics and Autonomy",
        )
        optional_subtheme = st.text_input(
            "Optional Subtheme",
            value="",
            placeholder="Example: Low-earth-orbit satellite networks, AI-enabled geospatial intelligence, small-cap beneficiaries",
        )
        ai_lens = st.selectbox("AI Lens", options=CROSS_SECTOR_AI_LENS_OPTIONS, index=1)
        report_mode = st.selectbox("Report Mode", options=cross_report_modes, index=0)
        time_horizon = st.selectbox("Time Horizon", options=CROSS_SECTOR_TIME_HORIZON_OPTIONS, index=3)
        audience_label = st.selectbox("Audience", options=CROSS_SECTOR_AUDIENCE_OPTIONS, index=0)
        include_small_cap_relevance = st.checkbox("Include small-cap relevance where appropriate", value=False)
        source_material = st.text_area("Source Material or Theme Adapter", value="", height=120)
        controls_left, controls_right = st.columns(2)
        model = controls_left.text_input("Model", value=DEFAULT_MODEL)
        output_format = controls_right.selectbox("Output Format", options=["html", "markdown"], index=0)
        submit = st.form_submit_button("Generate Cross-Sector Report")

    if not submit:
        return
    if not broad_theme.strip():
        st.error("Broad Theme is required for a cross-sector thematic report.")
        return
    if not api_key:
        st.error(API_KEY_MISSING_MESSAGE)
        return

    try:
        job = enqueue_cross_sector_report(
            {
                "broad_theme": broad_theme,
                "optional_subtheme": optional_subtheme,
                "ai_lens": ai_lens,
                "report_mode": report_mode,
                "time_horizon": time_horizon,
                "audience": audience_label,
                "include_small_cap_relevance": include_small_cap_relevance,
                "source_material": source_material,
                "model": model,
                "output_format": output_format,
                "send_email": output_format == "html",
            }
        )
    except Exception as exc:
        st.error(explain_generation_failure(exc))
        return
    _queue_result(job)


def _render_sector_form(api_key: str, state_path) -> None:
    sector_label_lookup = _sector_labels()
    sector_keys = list(sector_label_lookup.keys())
    restore_widget_value(state_path, "sector_report_sector", sector_keys[0], sector_keys)
    sector_key = st.selectbox(
        "Sector",
        options=sector_keys,
        format_func=lambda value: sector_label_lookup[value],
        key="sector_report_sector",
    )
    save_ui_state(state_path, {"sector_report_sector": sector_key})

    industry_options = _industry_options(sector_key)
    industry_values = [value for _, value in industry_options]
    restore_widget_value(state_path, "sector_report_industry", "balanced", industry_values)
    industry_key = st.selectbox(
        "Industry Focus",
        options=industry_values,
        format_func=lambda value: next(label for label, option_value in industry_options if option_value == value),
        key="sector_report_industry",
    )
    save_ui_state(state_path, {"sector_report_industry": industry_key})

    report_mode_options = get_report_mode_options()
    report_mode_values = list(report_mode_options.keys())
    restore_widget_value(state_path, "sector_report_mode", report_mode_values[0], report_mode_values)
    report_mode = st.selectbox(
        "Select report type",
        options=report_mode_values,
        format_func=lambda value: report_mode_options[value],
        key="sector_report_mode",
        help="Choose whether to generate an investment-oriented sector report or a more imaginative frontier use-case report.",
    )
    save_ui_state(state_path, {"sector_report_mode": report_mode})
    ambition = ""
    if report_mode == "frontier_possibilities":
        restore_widget_value(
            state_path,
            "sector_frontier_ambition",
            DEFAULT_FRONTIER_AMBITION,
            list(FRONTIER_AMBITION_LEVELS),
        )
        ambition = st.selectbox(
            "Ambition",
            options=list(FRONTIER_AMBITION_LEVELS),
            key="sector_frontier_ambition",
            help=(
                "Grounded gives the 1-3, 3-7, and 10+ year windows comparable space. "
                "Bold, the default, makes the 10+ year end state the centerpiece. "
                "Moonshot pushes that end state further. All three still refuse invented facts."
            ),
        )
        save_ui_state(state_path, {"sector_frontier_ambition": ambition})
    horizon_default = default_time_horizon_for_mode(report_mode)
    horizon_help = (
        "Frontier reports include a 10+ year end state. Ambition changes which window leads."
        if report_mode == "frontier_possibilities"
        else "Near-term and medium-term window for the investable report."
    )
    with st.form("sector_report_launcher_form"):
        audience = st.text_input("Audience", value=DEFAULT_AUDIENCE)
        time_horizon = st.text_input(
            "Time Horizon",
            value=horizon_default,
            key=f"sector_time_horizon_{report_mode}",
            help=horizon_help,
        )
        theme = st.text_input(
            "Specific thematic focus, if any",
            value="",
            placeholder="Example: robotics, healthcare delivery, energy infrastructure, customer service, product design",
        )
        style_notes = st.text_area("Style Notes", value="", height=80)
        special_instructions = st.text_area("Additional Special Instructions", value="", height=120)
        controls_left, controls_right = st.columns(2)
        model = controls_left.text_input("Model", value=DEFAULT_MODEL)
        output_format = controls_right.selectbox("Output Format", options=["html", "markdown"], index=0)
        submit = st.form_submit_button("Generate Sector Report")

    if not submit:
        return
    if not api_key:
        st.error(API_KEY_MISSING_MESSAGE)
        return

    try:
        job = enqueue_sector_report(
            {
                "sector_key": sector_key,
                "industry_focus_key": industry_key,
                "report_mode": report_mode,
                "audience": audience,
                "time_horizon": time_horizon,
                "style_notes": style_notes,
                "theme": theme,
                "user_special_instructions": special_instructions,
                "model": model,
                "output_format": output_format,
                "send_email": output_format == "html",
                **frontier_job_parameters(report_mode, ambition),
            }
        )
    except Exception as exc:
        st.error(explain_generation_failure(exc))
        return
    _queue_result(job)


def render_sector_report_launcher(api_key: str, state_path) -> None:
    st.subheader("Sector Report Launcher")
    st.caption("This launcher runs against your local repo checkout and writes prompt and report artifacts under out/streamlit.")
    report_scope = st.radio(
        "Report Scope",
        options=["Sector / Industry", "All Sectors / Cross-Sector Theme"],
        horizontal=True,
        key="sector_report_scope",
    )
    if report_scope == "All Sectors / Cross-Sector Theme":
        _render_cross_sector_form(api_key)
        return
    _render_sector_form(api_key, state_path)
