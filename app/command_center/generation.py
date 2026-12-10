"""Build, generate, validate, and save sector and cross-sector reports."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.claim_guard import ClaimGuardResult, apply_claim_guard
from app.command_center.history import write_report_metadata
from app.send_email import send_report
from scripts.generate_sector_report import (
    DEFAULT_MODEL,
    finalize_generated_report,
    generate_with_fallback,
    get_max_output_tokens_for_mode,
    get_missing_frontier_headings,
    get_xai_client,
    grounding_text_for_package,
)
from scripts.generate_sector_report import FRONTIER_MAX_OUTPUT_TOKENS
from scripts.render_prompt import (
    build_cross_sector_prompt_components,
    build_prompt_components,
    normalize_sector_name,
)
from scripts.resolve_sector_focus import build_focus_instruction
from scripts.send_sector_report import build_subject, html_to_plain_text


REPO_ROOT = Path(__file__).resolve().parents[2]
STREAMLIT_OUTPUT_DIR = REPO_ROOT / "out" / "streamlit"
def combine_special_instructions(focus_instruction: str, user_instructions: str) -> str:
    user_text = user_instructions.strip()
    if focus_instruction and user_text:
        return f"{focus_instruction} {user_text}"
    return focus_instruction or user_text


def _output_paths(prefix: str, output_format: str) -> tuple[Path, Path]:
    STREAMLIT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extension = "html" if output_format == "html" else "md"
    prompt_path = STREAMLIT_OUTPUT_DIR / f"prompt_{prefix}_{timestamp}.md"
    report_path = STREAMLIT_OUTPUT_DIR / f"report_{prefix}_{timestamp}.{extension}"
    return prompt_path, report_path


def _validation_payload(guard: ClaimGuardResult, missing_headings: list[str]) -> dict:
    return {
        "removed_figures": guard.removed_figures,
        "removed_quotations": guard.removed_quotations,
        "removed_citations": guard.removed_citations,
        "notes": guard.notes,
        "missing_headings": missing_headings,
    }


def _save_package(
    *,
    prompt_package: str,
    report: str,
    prompt_path: Path,
    report_path: Path,
    kind: str,
    subject: str,
    report_mode: str,
    output_format: str,
    model: str,
    guard: ClaimGuardResult,
    missing_headings: list[str],
    ambition: str = "",
    time_horizon: str = "",
) -> None:
    prompt_path.write_text(prompt_package, encoding="utf-8")
    report_path.write_text(report.rstrip() + "\n", encoding="utf-8")
    write_report_metadata(
        report_path,
        prompt_path=prompt_path,
        kind=kind,
        subject=subject,
        report_mode=report_mode,
        output_format=output_format,
        model=model,
        validation=_validation_payload(guard, missing_headings),
        ambition=ambition,
        time_horizon=time_horizon,
    )


def generate_sector_report_package(
    api_key: str,
    sector_key: str,
    industry_focus_key: str,
    report_mode: str,
    audience: str,
    time_horizon: str,
    style_notes: str,
    theme: str,
    user_special_instructions: str,
    model: str,
    output_format: str,
    ambition: str = "",
    on_progress=None,
) -> dict[str, object]:
    def progress(message: str) -> None:
        if on_progress is not None:
            on_progress(message)

    if not api_key:
        raise RuntimeError("XAI_API_KEY must be set to generate a sector report.")

    progress("Building the prompt package.")
    focus_instruction = build_focus_instruction(
        sector_key,
        industry_focus_key,
        report_mode=report_mode,
    )
    effective_special_instructions = combine_special_instructions(
        focus_instruction,
        user_special_instructions,
    )
    prompt_components = build_prompt_components(
        sector=sector_key,
        industry_focus=industry_focus_key,
        report_mode=report_mode,
        audience=audience,
        time_horizon=time_horizon,
        style_notes=style_notes,
        special_instructions=effective_special_instructions,
        theme=theme,
        ambition=ambition,
    )
    prompt_package = str(prompt_components["prompt_package"])
    normalized_mode = str(prompt_components["report_mode"])
    client = get_xai_client(api_key)
    max_output_tokens = get_max_output_tokens_for_mode(normalized_mode)

    progress("Calling xAI. The Responses API is tried first, then Chat Completions.")
    report = generate_with_fallback(
        client=client,
        api_key=api_key,
        model=model or DEFAULT_MODEL,
        max_output_tokens=max_output_tokens,
        output_format=output_format,
        system_prompt=str(prompt_components["system_prompt"]),
        sector_adapter=str(prompt_components["sector_adapter"]),
        user_prompt=str(prompt_components["user_prompt"]),
    )

    progress("Checking headings, HTML structure, and uncited figures.")
    final_text, guard, missing_headings = finalize_generated_report(
        report=report,
        output_format=output_format,
        prompt_package=prompt_package,
        client=client,
        model=model or DEFAULT_MODEL,
        max_output_tokens=max_output_tokens,
        source_text=grounding_text_for_package(prompt_package),
        repair_frontier=normalized_mode == "frontier_possibilities",
    )
    if normalized_mode == "frontier_possibilities" and missing_headings:
        missing = ", ".join(missing_headings)
        raise RuntimeError(f"Frontier report validation failed. Missing required headings: {missing}")

    progress("Saving the prompt and the report.")
    prompt_path, report_path = _output_paths(f"{sector_key}_{normalized_mode}", output_format)
    _save_package(
        prompt_package=prompt_package,
        report=final_text,
        prompt_path=prompt_path,
        report_path=report_path,
        kind="sector",
        subject=sector_key,
        report_mode=normalized_mode,
        output_format=output_format,
        model=model or DEFAULT_MODEL,
        guard=guard,
        missing_headings=missing_headings,
        ambition=str(prompt_components.get("ambition") or ""),
        time_horizon=time_horizon if normalized_mode == "frontier_possibilities" else "",
    )
    return {
        "prompt_package": prompt_package,
        "report": final_text,
        "prompt_path": prompt_path,
        "report_path": report_path,
        "effective_special_instructions": effective_special_instructions,
        "validation": _validation_payload(guard, missing_headings),
        "guard": guard,
    }


def generate_cross_sector_report_package(
    api_key: str,
    broad_theme: str,
    optional_subtheme: str,
    ai_lens: str,
    report_mode: str,
    time_horizon: str,
    audience: str,
    include_small_cap_relevance: bool,
    source_material: str,
    model: str,
    output_format: str,
    on_progress=None,
) -> dict[str, object]:
    def progress(message: str) -> None:
        if on_progress is not None:
            on_progress(message)

    if not api_key:
        raise RuntimeError("XAI_API_KEY must be set to generate a cross-sector report.")

    progress("Building the cross-sector prompt package.")
    small_cap_lens = (
        "Include small-cap relevance where appropriate."
        if include_small_cap_relevance
        else "Do not add a dedicated small-cap lens unless it is naturally relevant."
    )
    prompt_components = build_cross_sector_prompt_components(
        broad_theme=broad_theme,
        optional_subtheme=optional_subtheme,
        ai_lens=ai_lens,
        report_mode=report_mode,
        time_horizon=time_horizon,
        audience=audience,
        small_cap_lens=small_cap_lens,
        source_material=source_material,
    )
    prompt_package = str(prompt_components["prompt_package"])
    client = get_xai_client(api_key)
    normalized_mode = str(prompt_components["report_mode"])

    progress("Calling xAI. The Responses API is tried first, then Chat Completions.")
    report = generate_with_fallback(
        client=client,
        api_key=api_key,
        model=model or DEFAULT_MODEL,
        max_output_tokens=FRONTIER_MAX_OUTPUT_TOKENS,
        output_format=output_format,
        system_prompt=str(prompt_components["system_prompt"]),
        theme_context=str(prompt_components["theme_context"]),
        user_prompt=str(prompt_components["user_prompt"]),
        cross_sector=True,
    )
    progress("Checking HTML structure and uncited figures.")
    final_text, guard, missing_headings = finalize_generated_report(
        report=report,
        output_format=output_format,
        prompt_package=prompt_package,
        client=client,
        model=model or DEFAULT_MODEL,
        max_output_tokens=FRONTIER_MAX_OUTPUT_TOKENS,
        source_text=grounding_text_for_package(prompt_package),
        repair_frontier=False,
    )
    _ = missing_headings

    progress("Saving the prompt and the report.")
    theme_key = normalize_sector_name(broad_theme) or "cross_sector_theme"
    mode_key = normalize_sector_name(normalized_mode)
    prompt_path, report_path = _output_paths(f"cross_sector_{theme_key}_{mode_key}", output_format)
    _save_package(
        prompt_package=prompt_package,
        report=final_text,
        prompt_path=prompt_path,
        report_path=report_path,
        kind="cross_sector",
        subject=broad_theme.strip(),
        report_mode=normalized_mode,
        output_format=output_format,
        model=model or DEFAULT_MODEL,
        guard=guard,
        missing_headings=[],
    )
    return {
        "prompt_package": prompt_package,
        "report": final_text,
        "prompt_path": prompt_path,
        "report_path": report_path,
        "report_mode": normalized_mode,
        "validation": _validation_payload(guard, []),
        "guard": guard,
    }


def cross_sector_subject(broad_theme: str, report_mode: str) -> str:
    mode_label = report_mode.replace("_", " ").title()
    return f"[CROSS-SECTOR REPORT] {mode_label} - {broad_theme.strip()}"


def email_sector_report(sector_key: str, html_report: str) -> None:
    send_report(
        subject=build_subject(sector_key),
        body_text=html_to_plain_text(html_report),
        body_html=html_report,
    )


def email_cross_sector_report(broad_theme: str, report_mode: str, html_report: str) -> None:
    send_report(
        subject=cross_sector_subject(broad_theme, report_mode),
        body_text=html_to_plain_text(html_report),
        body_html=html_report,
    )


def frontier_heading_error(report_mode: str, report_text: str) -> str:
    if report_mode != "frontier_possibilities":
        return ""
    missing = get_missing_frontier_headings(report_text)
    if not missing:
        return ""
    return "Frontier report validation failed. Missing required headings: " + ", ".join(missing)
