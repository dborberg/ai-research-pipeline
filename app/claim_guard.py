"""Strip uncited figures, quotations, and source attributions from generated reports.

A specific figure, quotation, or citation is kept only when that same text appears
in the supplied source material. Interpretation stays in the report and is labeled
as analysis. Removed tokens are returned to the caller so the saved report itself
does not repeat the discarded text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import escape


_FIGURE_RE = re.compile(
    r"""
    \$\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|billion|trillion|bn|mn))?
    | \b\d+(?:\.\d+)?\s?%
    | \b\d+(?:\.\d+)?\s?(?:million|billion|trillion)\b
    | \b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b
    | \b\d+(?:\.\d+)?\s?(?:bps|basis\s+points)\b
    | \b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}\b
    | \b\d{1,2}/\d{1,2}/\d{2,4}\b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_QUOTE_RE = re.compile(r"[\"“]([^\"”\n]{12,}?)[\"”]")
_SOURCE_CITE_RE = re.compile(r"\s*\((?:Source|Sources)\s*:\s*([^)]+)\)", re.IGNORECASE)
_ACCORDING_RE = re.compile(
    r"\s*\b(?:according to|as reported by)\s+([^,.;\n]+)",
    re.IGNORECASE,
)
_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
_EVIDENCE_NOTE_MARKER = 'data-evidence-note="true"'
_MARKDOWN_NOTE_MARKER = "> **Evidence note.**"
_NONE_VALUES = {
    "none provided.",
    "none specified.",
    "none supplied.",
    "not requested.",
}


@dataclass
class ClaimGuardResult:
    text: str
    removed_figures: list[str] = field(default_factory=list)
    removed_quotations: list[str] = field(default_factory=list)
    removed_citations: list[str] = field(default_factory=list)

    @property
    def notes(self) -> list[str]:
        notes: list[str] = []
        if self.removed_figures:
            notes.append(f"Removed {len(self.removed_figures)} uncited figure(s).")
        if self.removed_quotations:
            notes.append(f"Removed {len(self.removed_quotations)} uncited quotation(s).")
        if self.removed_citations:
            notes.append(f"Removed {len(self.removed_citations)} unsupported citation(s).")
        return notes


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value).casefold().strip()


def _supported(token: str, source_norm: str) -> bool:
    candidates = {
        _normalize(token),
        _normalize(token.replace("$", "")),
        _normalize(token.replace(",", "")),
    }
    return any(candidate and candidate in source_norm for candidate in candidates)


def _tidy(text: str) -> str:
    cleaned = re.sub(r"[ ]{2,}", " ", text)
    cleaned = re.sub(r" +([.,;:])", r"\1", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    return cleaned


def clean_plain_text(text: str, source_text: str, result: ClaimGuardResult) -> str:
    source_norm = _normalize(source_text)

    def replace_quote(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if _supported(inner, source_norm):
            return match.group(0)
        result.removed_quotations.append(inner)
        return "[uncited quotation removed]"

    def replace_citation(match: re.Match[str]) -> str:
        name = match.group(1).strip()
        if _supported(name, source_norm):
            return match.group(0)
        result.removed_citations.append(name)
        return ""

    def replace_figure(match: re.Match[str]) -> str:
        token = match.group(0).strip()
        if _supported(token, source_norm):
            return match.group(0)
        result.removed_figures.append(token)
        return "[uncited figure removed]"

    cleaned = _QUOTE_RE.sub(replace_quote, text)
    cleaned = _SOURCE_CITE_RE.sub(replace_citation, cleaned)
    cleaned = _ACCORDING_RE.sub(replace_citation, cleaned)
    cleaned = _FIGURE_RE.sub(replace_figure, cleaned)
    return _tidy(cleaned)


def _evidence_summary() -> str:
    return (
        "Analysis: interpretive statements in this report are analysis, not reported fact. "
        "Specific figures, quotations, and source attributions are kept only when that same "
        "text appears in the supplied source material. Uncited figures, quotations, and "
        "citations are removed before the report is saved."
    )


def _insert_html_banner(html_text: str) -> str:
    if _EVIDENCE_NOTE_MARKER in html_text:
        return html_text
    banner = (
        '<p data-evidence-note="true" style="margin: 0 0 16px 0; padding: 10px 12px; '
        'background: #f8fafc; border: 1px solid #e5e7eb;">'
        f"<strong>Evidence note.</strong> {escape(_evidence_summary())}</p>"
    )
    match = re.search(r"(?is)<body[^>]*>", html_text)
    if match:
        return html_text[: match.end()] + banner + html_text[match.end() :]
    return banner + html_text


def _insert_markdown_banner(text: str) -> str:
    if _MARKDOWN_NOTE_MARKER in text:
        return text
    banner = f"{_MARKDOWN_NOTE_MARKER} {_evidence_summary()}\n\n"
    return banner + text


def _clean_html(html_text: str, source_text: str, result: ClaimGuardResult) -> str:
    parts = _TAG_SPLIT_RE.split(html_text)

    def clean_part(part: str, index: int) -> str:
        if part.startswith("<"):
            return part
        previous_tags = "".join(parts[:index])
        if _EVIDENCE_NOTE_MARKER in previous_tags and "</p>" not in previous_tags.rsplit(_EVIDENCE_NOTE_MARKER, 1)[-1]:
            return part
        return clean_plain_text(part, source_text, result)

    return "".join(clean_part(part, index) for index, part in enumerate(parts))


def apply_claim_guard(text: str, source_text: str, output_format: str) -> ClaimGuardResult:
    result = ClaimGuardResult(text=text or "")
    if output_format == "html":
        cleaned = _clean_html(result.text, source_text, result)
        result.text = _insert_html_banner(cleaned)
    else:
        cleaned = clean_plain_text(result.text, source_text, result)
        result.text = _insert_markdown_banner(cleaned)
    return result
