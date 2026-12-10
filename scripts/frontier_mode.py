"""Frontier-possibilities ambition, horizon, and adapter-brake rewriting.

Realistic Investable Impact keeps the sector adapter text as written.
Frontier mode rewrites ambition-suppressing "do not" brakes so they still
block factual misstatement, without telling the model to shrink the 10+ year
end state.
"""

from __future__ import annotations

import re


FRONTIER_AMBITION_LEVELS = ("Grounded", "Bold", "Moonshot")
DEFAULT_FRONTIER_AMBITION = "Bold"
INVESTABLE_DEFAULT_TIME_HORIZON = "1-3 years and 3-7 years"
FRONTIER_DEFAULT_TIME_HORIZON = "1-3 years, 3-7 years, and a 10+ year end state"

_AMBITION_ALIASES = {level.casefold(): level for level in FRONTIER_AMBITION_LEVELS}

_POSTURES = {
    "Grounded": (
        "Ambition posture: Grounded. Give the 1-3 year, 3-7 year, and 10+ year windows "
        "comparable space. The end state is required. Describe the sector with generative, "
        "agentic, multimodal, and, where relevant, physical AI woven in, on trajectories that "
        "extend capabilities already visible in the supplied material or in plain engineering "
        "logic. Do not use gating factors to delete the end state."
    ),
    "Bold": (
        "Ambition posture: Bold. The 10+ year end state is the centerpiece. Treat the 1-3 year "
        "and 3-7 year sections as bridges into that end state, not as the ceiling of the report. "
        "Where the sector can use them, show agentic systems, multimodal models, and physical AI "
        "or robotics entering workflows, products, and infrastructure. Push past faster versions "
        "of today's tasks."
    ),
    "Moonshot": (
        "Ambition posture: Moonshot. Let the 10+ year end state dominate the report. Keep the "
        "1-3 year and 3-7 year sections as short bridges. Describe how the sector could operate "
        "when agentic, multimodal, and physical AI are fully woven in, including operating models "
        "that do not exist today. What has to be true may be demanding. Do not use those "
        "conditions to walk the scenario back to today's workflow. Moonshot still obeys the fact "
        "rules: do not invent current facts, figures, quotations, company capabilities, or citations."
    ),
}

_ADAPTER_BANNER = (
    "Frontier-mode reading of this adapter: use it for sector specificity "
    "(business models, workflows, value chain, and real constraints). "
    "Ambition-suppressing cautions have been rewritten below into factual boundaries. "
    "Those boundaries forbid invented current capabilities, figures, quotes, and citations. "
    "They are not reasons to drop or shrink the 10+ year end state."
)

_TRAP_HEADING = "## Sector-Specific Analytical Traps to Avoid"
_FRONTIER_TRAP_HEADING = "## Risks and Gating Factors for the Frontier Report"
_TRAP_INTRO = (
    "Consolidate every item below into the report's single Risks and Gating Factors section. "
    "Do not repeat these items as hedges on individual scenarios. "
    "A 10+ year end state may still explore the underlying possibility as a scenario. "
    "Use the items as what has to be true and as signposts to watch."
)

_HEADING_RE = re.compile(rf"^{re.escape(_TRAP_HEADING)}\s*$", re.MULTILINE)
_INLINE_RE = re.compile(
    r"^([-*]\s*)Sector-specific analytical traps to avoid:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_CLAUSE_SPLIT_RE = re.compile(r";\s+(?=do not\b)", re.IGNORECASE)
_FRAMED_RE = re.compile(
    r"^do not\s+(?:treat|present|frame)\s+(.+?)\s+as\s+(.+)$",
    re.IGNORECASE,
)
_OVERSTATE_RE = re.compile(r"^do not\s+overstate\s+(.+)$", re.IGNORECASE)
_ASSUME_RE = re.compile(r"^do not\s+assume\s+(.+)$", re.IGNORECASE)
_IGNORE_RE = re.compile(r"^do not\s+ignore\s+(.+)$", re.IGNORECASE)
_WITHOUT_RE = re.compile(r"\s+without\s+", re.IGNORECASE)

_PILLAR_REWRITES: tuple[tuple[str, str], ...] = (
    (
        "Distinguish workflow support from true clinical autonomy.",
        "Distinguish workflow support from true clinical autonomy when describing what is true today. "
        "Clinical autonomy may still be a 10+ year end-state scenario.",
    ),
    (
        "Analyze where Gen AI may accelerate knowledge work in discovery and development versus where biology, trial design, and regulatory evidence remain the true bottlenecks.",
        "Analyze where Gen AI may accelerate knowledge work in discovery and development. "
        "Biology, trial design, and regulatory evidence belong in What has to be true and Signposts to watch. "
        "They are not a reason to keep therapeutic scenarios inside today's timelines.",
    ),
    (
        "Frame this as augmentation of clinicians and care teams, not a simplistic replacement narrative.",
        "Near-term clinical use is augmentation of clinicians and care teams. "
        "The 10+ year end state may still explore deeper role change, including narrower task displacement, as a scenario. "
        "Do not claim clinicians are being replaced today unless the supplied source says so.",
    ),
    (
        "Be specific about where decision support may become economically meaningful before full diagnostic delegation becomes acceptable.",
        "Be specific about where decision support may become economically meaningful on the way to the end state. "
        "Full diagnostic delegation may still be part of the 10+ year scenario. "
        "Acceptability belongs under What has to be true.",
    ),
    (
        "Frame this as a long-duration scenario, not a near-term certainty.",
        "In-home robotics and physical AI belong in the 10+ year end state. "
        "Do not describe them as a current or 1-3 year certainty unless the supplied source says so. "
        "Safety, dexterity, trust, cost, liability, and reimbursement are gating factors in the single "
        "Risks and Gating Factors section, not reasons to omit the scenario.",
    ),
)

_EXPLORE = (
    "The 10+ year end state may still explore the underlying possibility as a scenario. "
    "Do not use this constraint to shrink or drop the scenario."
)


def default_time_horizon_for_mode(report_mode: str) -> str:
    """Investable reports stay on 1-3 and 3-7 years. Frontier adds the 10+ year end state."""
    normalized = report_mode.strip().lower().replace(" ", "_").replace("-", "_")
    if "frontier" in normalized:
        return FRONTIER_DEFAULT_TIME_HORIZON
    return INVESTABLE_DEFAULT_TIME_HORIZON


def normalize_frontier_ambition(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return DEFAULT_FRONTIER_AMBITION
    resolved = _AMBITION_ALIASES.get(text.casefold())
    if resolved is None:
        allowed = ", ".join(FRONTIER_AMBITION_LEVELS)
        raise ValueError(f"Unsupported frontier ambition '{value}'. Expected one of: {allowed}.")
    return resolved


def frontier_ambition_posture(value: str | None) -> str:
    return _POSTURES[normalize_frontier_ambition(value)]


def frontier_job_parameters(report_mode: str, ambition: str | None) -> dict[str, str]:
    """Parameters to merge into a sector job. Empty unless the job is frontier mode."""
    if report_mode != "frontier_possibilities":
        return {}
    return {"ambition": normalize_frontier_ambition(ambition)}


def rewrite_frontier_sector_adapter(adapter_text: str) -> str:
    text = adapter_text.strip()
    if text.startswith("Frontier-mode reading of this adapter:"):
        return text
    rewritten = text
    for original, replacement in _PILLAR_REWRITES:
        rewritten = rewritten.replace(original, replacement)
    rewritten = _rewrite_trap_region(rewritten)
    return f"{_ADAPTER_BANNER}\n\n{rewritten.strip()}\n"


def _rewrite_trap_region(text: str) -> str:
    heading_match = _HEADING_RE.search(text)
    if heading_match:
        tail = text[heading_match.end() :]
        next_heading = re.search(r"(?m)^## ", tail)
        if next_heading:
            trap_body = tail[: next_heading.start()]
            rest = tail[next_heading.start() :]
        else:
            trap_body = tail
            rest = ""
        return text[: heading_match.start()] + _render_trap_section(trap_body) + rest

    inline = _INLINE_RE.search(text)
    if inline:
        rendered = _render_trap_section(inline.group(2)).rstrip() + "\n"
        return text[: inline.start()] + rendered + text[inline.end() :]
    return text


def _render_trap_section(body: str) -> str:
    clauses = _iter_clauses(body)
    bullets = "\n".join(f"- {rewrite_adapter_clause(clause)}" for clause in clauses)
    if not bullets:
        bullets = "- None supplied."
    return f"{_FRONTIER_TRAP_HEADING}\n\n{_TRAP_INTRO}\n\n{bullets}\n"


def _iter_clauses(body: str) -> list[str]:
    clauses: list[str] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("- ", "* ")):
            line = line[2:].strip()
        for part in _CLAUSE_SPLIT_RE.split(line):
            part = part.strip()
            if part:
                clauses.append(part)
    if clauses:
        return clauses
    compact = " ".join(body.split())
    if not compact:
        return []
    return [part.strip() for part in _CLAUSE_SPLIT_RE.split(compact) if part.strip()]


def rewrite_adapter_clause(clause: str) -> str:
    text = " ".join(clause.split()).strip()
    primary = text.split(";")[0].strip()
    lowered = primary.casefold()

    if lowered.startswith("do not let the report ") or lowered.startswith("do not reduce the sector"):
        return _ensure_period(primary)

    if lowered.startswith(("do not confuse ", "do not blur ", "do not mistake ", "do not conflate ")):
        return (
            "Factual boundary: "
            + _lower_first(_ensure_period(primary))
            + " A supplied study, launch, deal, pilot, or regulation may still be a seed signal. "
            + _EXPLORE
        )

    framed = _FRAMED_RE.match(primary)
    if framed:
        subject = framed.group(1).strip()
        claim = framed.group(2).strip().rstrip(".")
        return (
            "Factual boundary: do not assert as a current fact that "
            f"{subject} already counts as {claim}. "
            "The 10+ year end state may still explore that possibility as a scenario. "
            "Put what has to be true and the signposts to watch in the single Risks and Gating Factors section. "
            "Do not use this constraint to shrink or drop the scenario."
        )

    overstate = _OVERSTATE_RE.match(primary)
    if overstate:
        body, extra = _without_clause(overstate.group(1))
        return (
            "Factual boundary: do not invent figures about "
            f"{body}, and do not state that as a current fact. "
            + extra
            + _EXPLORE
        )

    assume = _ASSUME_RE.match(primary)
    if assume:
        body = _strip_leading_that(assume.group(1).strip().rstrip("."))
        return (
            "Factual boundary: do not state as a current fact that "
            f"{body}. "
            "Put what has to be true and the signposts to watch in the single Risks and Gating Factors section. "
            + _EXPLORE
        )

    ignore = _IGNORE_RE.match(primary)
    if ignore:
        body = ignore.group(1).strip().rstrip(".")
        return (
            "Gating factor for the single Risks and Gating Factors section, not a per-scenario hedge: "
            f"{body}. "
            "The 10+ year end state may still explore past this constraint as a scenario. "
            "Do not use it to shrink or drop the scenario."
        )

    let_match = re.match(r"^do not let\s+(.+)$", primary, flags=re.IGNORECASE)
    if let_match:
        body = let_match.group(1).strip().rstrip(".")
        return (
            "Factual boundary: do not describe this as already true, and do not use it to shrink the end state: "
            f"{body}. "
            "Put the constraint in Risks and Gating Factors. "
            + _EXPLORE
        )

    if lowered.startswith("do not "):
        rest = re.sub(r"^do not\s+", "", primary, count=1, flags=re.IGNORECASE).rstrip(".")
        return (
            "Factual boundary: do not state this as a current fact: "
            f"{rest}. "
            "Put the constraint in Risks and Gating Factors. "
            + _EXPLORE
        )

    return _ensure_period(primary)


def _without_clause(body: str) -> tuple[str, str]:
    parts = _WITHOUT_RE.split(body.strip().rstrip("."), maxsplit=1)
    if len(parts) == 2:
        constraint = re.sub(r"^acknowledging\s+", "", parts[1].strip(), flags=re.IGNORECASE).rstrip(".")
        extra = f"Record this only in Risks and Gating Factors: {constraint}. "
        return parts[0].strip().rstrip("."), extra
    return body.strip().rstrip("."), ""


def _strip_leading_that(text: str) -> str:
    if text.casefold().startswith("that "):
        return text[5:]
    return text


def _lower_first(text: str) -> str:
    if not text:
        return text
    if len(text) > 1 and text[1].isupper():
        return text
    return text[0].lower() + text[1:]


def _ensure_period(text: str) -> str:
    stripped = text.strip()
    if not stripped or stripped.endswith((".", "!", "?")):
        return stripped
    return stripped + "."
