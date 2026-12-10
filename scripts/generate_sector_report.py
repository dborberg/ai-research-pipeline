#!/usr/bin/env python3
"""Generate a sector report from an assembled prompt package."""

from __future__ import annotations

import argparse
import re
import sys
import time
from html import escape, unescape
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.claim_guard import ClaimGuardResult, apply_claim_guard
from app.runtime_secrets import get_xai_api_key
from app.xai_client import XAIClient, reasoning_model_name, report_timeout_seconds


DEFAULT_MODEL = reasoning_model_name()
DEFAULT_MAX_OUTPUT_TOKENS = 2800
FRONTIER_MAX_OUTPUT_TOKENS = 6400
GENERATION_ATTEMPTS = 3
DEFAULT_OUTPUT_FORMAT = "markdown"
FRONTIER_REQUIRED_HEADINGS = [
    "Executive Summary",
    "The Big Shift",
    "End State: What the Sector Could Look Like",
    "Near-Term Possibilities: From Assistance to New Workflows",
    "Medium-Term Possibilities: New Capabilities That Do Not Exist at Scale Today",
    "Frontier Scenario: A Day in the Life",
    "Risks and Gating Factors",
    "Bottom Line",
]
FRONTIER_SECTION_BUDGET_GUIDANCE = (
    "Keep the overall report concise enough to finish cleanly, and make the end state the longest section. "
    "Use 2 short paragraphs for Executive Summary, leading with the 10+ year end state. "
    "Use 1-2 compact paragraphs for The Big Shift. "
    "Provide exactly 4 end-state scenarios under 'End State: What the Sector Could Look Like', each with a seed signal, "
    "what it could look like, why it matters, what has to be true, and signposts to watch. "
    "Provide exactly 3 concise Near-Term use cases and exactly 3 Medium-Term use cases with the same fields. "
    "Use 2-4 short paragraphs for Frontier Scenario: A Day in the Life. "
    "Use one consolidated Risks and Gating Factors section. Do not hedge each scenario. "
    "Do not prefix sections or paragraphs with 'Analysis:'. "
    "Use 2 short paragraphs for Bottom Line. "
    "If length is a risk, shorten the near-term and medium-term sections before shortening the end state."
)


def get_xai_client(api_key: str):
    if not api_key:
        raise RuntimeError("XAI_API_KEY must be set to generate a sector report.")
    return XAIClient(
        api_key=api_key,
        model=reasoning_model_name(),
        timeout=report_timeout_seconds(),
        max_retries=0,
    )


def get_max_output_tokens_for_mode(report_mode: str) -> int:
    if report_mode == "frontier_possibilities":
        return FRONTIER_MAX_OUTPUT_TOKENS
    return DEFAULT_MAX_OUTPUT_TOKENS


def get_max_output_tokens_for_prompt(prompt_package: str) -> int:
    if is_frontier_prompt_package(prompt_package):
        return FRONTIER_MAX_OUTPUT_TOKENS
    return DEFAULT_MAX_OUTPUT_TOKENS


def is_transient_model_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status is not None:
        return status in {408, 409, 429, 500, 502, 503, 504}
    name = exc.__class__.__name__.lower()
    if name in {"timeouterror", "apitimeouterror", "apiconnectionerror", "ratelimiterror", "internalservererror"}:
        return True
    text = str(exc).lower()
    transient_tokens = (
        "timeout",
        "timed out",
        "rate limit",
        "ratelimit",
        "429",
        "500",
        "502",
        "503",
        "504",
        "overloaded",
        "temporarily",
        "connection reset",
        "connection aborted",
        "connection error",
        "service unavailable",
    )
    return any(token in text for token in transient_tokens)


def _retry_call(operation):
    last_error = None
    for attempt in range(1, GENERATION_ATTEMPTS + 1):
        try:
            return operation()
        except Exception as exc:
            last_error = exc
            if attempt >= GENERATION_ATTEMPTS or not is_transient_model_error(exc):
                if attempt >= GENERATION_ATTEMPTS and is_transient_model_error(exc):
                    raise RuntimeError(f"{exc} (after {attempt} attempts)") from exc
                raise
            time.sleep(0.4 * attempt)
    raise last_error


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Prompt package not found: {path}") from exc


def build_generation_user_prompt(sector_adapter: str, user_prompt: str, output_format: str) -> str:
    output_instructions = (
        "Return only the finished report in markdown.\n"
        "- Aim for the lower half of the allowed report length unless the prompt explicitly requires more detail.\n"
        "- Prioritize a complete report over extra detail if there is any risk of truncation.\n"
        "- Do not end with unfinished bullets, unfinished sentences, or incomplete sections.\n"
        "- Ensure the Bottom Line section is fully completed.\n"
        "- Do not add meta commentary about the prompt package.\n"
    )

    if output_format == "html":
        output_instructions = (
            "Return only the finished report as complete HTML.\n"
            "- Use semantic tags such as <html>, <body>, <h1>, <h2>, <p>, <ul>, <ol>, and <li>.\n"
            "- Do not include style, class, or id attributes. Email styling is applied after generation.\n"
            "- Never place a heading inside a list item.\n"
            "- Close every <ul> and <ol> before the next heading.\n"
            "- Do not glue tags together. Every tag must end with > before the next tag begins.\n"
            "- Aim for the lower half of the allowed report length unless the prompt explicitly requires more detail.\n"
            "- Prioritize a complete report over extra detail if there is any risk of truncation.\n"
            "- Do not end with unfinished bullets, unfinished sentences, incomplete sections, or incomplete HTML.\n"
            "- Ensure the Bottom Line section is fully completed.\n"
            "- Do not wrap the HTML in markdown fences.\n"
            "- Do not add meta commentary about the prompt package.\n"
        )

    return (
        "You are executing a sector-specific Generative AI report request.\n\n"
        "Execution rules:\n"
        "- Treat the system message as the governing instruction layer.\n"
        "- Treat the 'Sector Adapter' section below as the sector-specific context layer.\n"
        "- Treat the 'User Prompt' section below as the active task and mode-specific requirements.\n"
        f"{output_instructions}\n"
        "Sector Adapter follows:\n\n"
        f"{sector_adapter}\n\n"
        "User Prompt follows:\n\n"
        f"{user_prompt}"
    )


def build_cross_sector_generation_user_prompt(theme_context: str, user_prompt: str, output_format: str) -> str:
    output_instructions = (
        "Return only the finished cross-sector thematic report in markdown.\n"
        "- Aim for the lower half of the allowed report length unless the prompt explicitly requires more detail.\n"
        "- Prioritize a complete report over extra detail if there is any risk of truncation.\n"
        "- Do not end with unfinished bullets, unfinished sentences, or incomplete sections.\n"
        "- Do not add meta commentary about the prompt package.\n"
    )

    if output_format == "html":
        output_instructions = (
            "Return only the finished cross-sector thematic report as complete HTML.\n"
            "- Use semantic tags such as <html>, <body>, <h1>, <h2>, <p>, <ul>, <ol>, and <li>.\n"
            "- Do not include style, class, or id attributes. Email styling is applied after generation.\n"
            "- Never place a heading inside a list item.\n"
            "- Close every <ul> and <ol> before the next heading.\n"
            "- Do not glue tags together. Every tag must end with > before the next tag begins.\n"
            "- Aim for the lower half of the allowed report length unless the prompt explicitly requires more detail.\n"
            "- Prioritize a complete report over extra detail if there is any risk of truncation.\n"
            "- Do not end with unfinished bullets, unfinished sentences, incomplete sections, or incomplete HTML.\n"
            "- Do not wrap the HTML in markdown fences.\n"
            "- Do not add meta commentary about the prompt package.\n"
        )

    return (
        "You are executing a cross-sector thematic report request.\n\n"
        "Execution rules:\n"
        "- Treat the system message as the governing instruction layer.\n"
        "- Treat the 'Theme Context' section below as the run-specific cross-sector context layer.\n"
        "- Treat the 'User Prompt' section below as the active task and mode-specific requirements.\n"
        "- Do not require or infer a GICS sector, industry group, industry, or sub-industry.\n"
        f"{output_instructions}\n"
        "Theme Context follows:\n\n"
        f"{theme_context}\n\n"
        "User Prompt follows:\n\n"
        f"{user_prompt}"
    )


def extract_text_from_response(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    outputs = getattr(response, "output", None) or []
    collected: list[str] = []

    for item in outputs:
        content_items = getattr(item, "content", None) or []
        for content_item in content_items:
            text_value = getattr(content_item, "text", None)
            if isinstance(text_value, str) and text_value.strip():
                collected.append(text_value.strip())

    if collected:
        return "\n\n".join(collected).strip()

    raise RuntimeError("The model response did not contain any text output.")


def extract_text_from_chat_completion(response: Any) -> str:
    choices = getattr(response, "choices", None) or []
    if not choices:
        raise RuntimeError("The chat completion response did not contain any choices.")

    message = getattr(choices[0], "message", None)
    if message is None:
        raise RuntimeError("The chat completion response did not contain a message.")

    content = getattr(message, "content", None)
    if isinstance(content, str) and content.strip():
        return content.strip()

    collected: list[str] = []
    if isinstance(content, (list, tuple)):
        for part in content:
            if isinstance(part, str) and part.strip():
                collected.append(part.strip())
                continue

            text_value = getattr(part, "text", None)
            if isinstance(text_value, str) and text_value.strip():
                collected.append(text_value.strip())
                continue

            if isinstance(part, dict):
                direct_text = part.get("text")
                if isinstance(direct_text, str) and direct_text.strip():
                    collected.append(direct_text.strip())
                    continue

                nested_text = part.get("text", {})
                if isinstance(nested_text, dict):
                    value = nested_text.get("value")
                    if isinstance(value, str) and value.strip():
                        collected.append(value.strip())

    if collected:
        return "\n\n".join(collected).strip()

    refusal = getattr(message, "refusal", None)
    if isinstance(refusal, str) and refusal.strip():
        raise RuntimeError(f"The model refused to provide text output: {refusal.strip()}")

    raise RuntimeError("The chat completion response did not contain any text output.")


def normalize_html_output(text: str) -> str:
    stripped = text.strip()
    stripped = re.sub(r"^```html\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"^```\s*", "", stripped)
    stripped = re.sub(r"\s*```$", "", stripped)

    if "<html" in stripped.lower():
        return repair_common_html_artifacts(stripped)

    if "<body" in stripped.lower():
        return repair_common_html_artifacts(f"<html>{stripped}</html>")

    if re.search(r"(?i)<(h1|h2|h3|p|ul|ol|li|div|section|article)\b", stripped):
        return repair_common_html_artifacts(
            "<html><body style=\"font-family: Arial, sans-serif; font-size: 14px; "
            "line-height: 1.6; color: #111827;\">"
            f"{stripped}"
            "</body></html>"
        )

    escaped = escape(stripped)
    escaped = escaped.replace("\n\n", "</p><p>").replace("\n", "<br />")
    body = (
        "<html><body style=\"font-family: Arial, sans-serif; font-size: 14px; "
        "line-height: 1.6; color: #111827;\">"
        f"<p>{escaped}</p>"
        "</body></html>"
    )
    return repair_common_html_artifacts(body)


_GLUED_TAG_RE = re.compile(r"(?is)<(?:h[1-6]|li|p|div|span|ul|ol|strong|em)\b[^<>]*<(?=[A-Za-z/!])")
_LIST_OR_HEADING_RE = re.compile(r"(?is)<(/?)(ul|ol|h[1-6])\b[^<>]*>")
_STYLE_ATTR_RE = re.compile(r"""(?is)\sstyle\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""")
_LI_THEN_HEADING_RE = re.compile(r"(?is)<li\b[^<>]*>\s*(?=<h[1-6]\b)")
_EMPTY_LIST_RE = re.compile(r"(?is)<(ol|ul)\b[^<>]*>\s*</\1>")
_EMAIL_STYLES = {
    "body": "font-family: Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #111827; margin: 0; padding: 16px;",
    "h1": "font-size: 22px; line-height: 1.3; margin: 0 0 12px 0; color: #111827;",
    "h2": "font-size: 18px; line-height: 1.3; margin: 22px 0 8px 0; color: #111827;",
    "h3": "font-size: 15px; line-height: 1.35; margin: 16px 0 6px 0; color: #111827;",
    "p": "margin: 0 0 12px 0;",
    "ul": "margin: 0 0 12px 20px; padding: 0;",
    "ol": "margin: 0 0 12px 20px; padding: 0;",
    "li": "margin: 0 0 6px 0;",
}


def _drop_glued_tags(text: str) -> str:
    previous = None
    current = text
    while previous != current:
        previous = current
        current = _GLUED_TAG_RE.sub("<", current)
    return current


def _close_lists_before_headings(text: str) -> str:
    text = _LI_THEN_HEADING_RE.sub("", text)
    stack: list[str] = []
    pieces: list[str] = []
    cursor = 0
    for match in _LIST_OR_HEADING_RE.finditer(text):
        pieces.append(text[cursor:match.start()])
        closing = match.group(1) == "/"
        name = match.group(2).lower()
        if name in {"ul", "ol"}:
            if closing and name in stack:
                while stack and stack[-1] != name:
                    pieces.append(f"</{stack.pop()}>")
                if stack and stack[-1] == name:
                    stack.pop()
            elif not closing:
                stack.append(name)
            pieces.append(match.group(0))
        else:
            if not closing:
                while stack:
                    pieces.append(f"</{stack.pop()}>")
            pieces.append(match.group(0))
        cursor = match.end()
    pieces.append(text[cursor:])
    while stack:
        pieces.append(f"</{stack.pop()}>")
    return "".join(pieces)


def _apply_email_styles(text: str) -> str:
    try:
        from lxml import html as lhtml
    except ModuleNotFoundError:
        return text

    parser = lhtml.HTMLParser(recover=True)
    root = lhtml.fromstring(text, parser=parser)
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        style = _EMAIL_STYLES.get(element.tag.lower())
        if style:
            element.set("style", style)
    rendered = lhtml.tostring(root, encoding="unicode", method="html")
    if "<html" not in rendered.lower():
        rendered = f"<html>{rendered}</html>"
    return rendered


def repair_common_html_artifacts(text: str) -> str:
    repaired = text
    repaired = re.sub(
        r"(?is)<h([1-6])\s+style<\s*h\1\s+style=(?:\"[^\"]*\"|'[^']*'|[^\s>]*)\s*>",
        r"<h\1>",
        repaired,
    )
    repaired = _drop_glued_tags(repaired)
    repaired = _STYLE_ATTR_RE.sub("", repaired)
    repaired = _close_lists_before_headings(repaired)
    repaired = _EMPTY_LIST_RE.sub("", repaired)
    repaired = re.sub(r"(?is)</ol>\s*</ol>", "</ol>", repaired)
    repaired = re.sub(r"(?is)</ul>\s*</ul>", "</ul>", repaired)
    return _apply_email_styles(repaired)


def has_malformed_html_artifacts(text: str) -> bool:
    artifact_patterns = [
        r"(?is)<h[1-6]\s+style<\s*h[1-6]\s+style=",
        r"(?is)<(?:h[1-6]|li|p|div|span|ul|ol)\b[^<>]*<(?=[A-Za-z/!])",
        r"(?is)<li\b[^<>]*>\s*<h[1-6]\b",
        r"(?is)<li\b[^<>]*<h[1-6]\b",
    ]
    return any(re.search(pattern, text) for pattern in artifact_patterns)


def normalize_markdown_output(text: str) -> str:
    return text.strip()


def is_frontier_prompt_package(prompt_package: str) -> bool:
    return "This is the Frontier Possibilities version" in prompt_package


def extract_prompt_package_section(prompt_package: str, heading: str) -> str:
    pattern = rf"(?ms)^## {re.escape(heading)}\n\n(.*?)(?=^## |\Z)"
    match = re.search(pattern, prompt_package)
    if not match:
        raise RuntimeError(f"Prompt package is missing required section: {heading}")
    return match.group(1).strip()


def parse_prompt_package(prompt_package: str) -> dict[str, str]:
    return {
        "report_mode": extract_prompt_package_section(prompt_package, "Report Mode"),
        "system_prompt": extract_prompt_package_section(prompt_package, "System Prompt"),
        "sector_adapter": extract_prompt_package_section(prompt_package, "Sector Adapter"),
        "user_prompt": extract_prompt_package_section(prompt_package, "User Prompt"),
    }


def strip_html_for_validation(text: str) -> str:
    stripped = re.sub(r"(?is)<script.*?>.*?</script>", " ", text)
    stripped = re.sub(r"(?is)<style.*?>.*?</style>", " ", stripped)
    stripped = re.sub(r"(?i)<br\s*/?>", "\n", stripped)
    stripped = re.sub(r"</(p|div|h1|h2|h3|h4|h5|h6|li|section|article)>", "\n", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"<[^>]+>", " ", stripped)
    stripped = unescape(stripped)
    stripped = re.sub(r"[ \t]+", " ", stripped)
    stripped = re.sub(r"\n+", "\n", stripped)
    return stripped


def get_missing_frontier_headings(report_text: str) -> list[str]:
    normalized = strip_html_for_validation(report_text)
    return [heading for heading in FRONTIER_REQUIRED_HEADINGS if heading not in normalized]


def repair_frontier_report(
    client: Any,
    prompt_package: str,
    current_report: str,
    model: str,
    output_format: str,
    max_output_tokens: int,
) -> str:
    format_instruction = "markdown"
    if output_format == "html":
        format_instruction = "semantic HTML with no style attributes"

    required_headings = "\n".join(f"- {heading}" for heading in FRONTIER_REQUIRED_HEADINGS)
    response = _retry_call(lambda: client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "developer",
                "content": (
                    "You are repairing a frontier possibilities report so it matches the required structure exactly. "
                    "Preserve grounded content, keep the tone imaginative but credible, avoid fabricated facts, "
                    "and return only the revised report."
                ),
            },
            {
                "role": "user",
                "content": (
                    "The following frontier report draft is missing required headings or used substitute headings. "
                    f"Rewrite it in {format_instruction} using exactly these headings:\n"
                    f"{required_headings}\n\n"
                    "Keep the report grounded, sector-specific, and complete. "
                    "Keep the 10+ year end state as the centerpiece. "
                    f"{FRONTIER_SECTION_BUDGET_GUIDANCE} "
                    "Do not leave any section unfinished. "
                    "Do not prefix sections or paragraphs with 'Analysis:'. "
                    "Do not add fabricated products, partnerships, financial figures, adoption statistics, or regulatory claims.\n\n"
                    "Prompt package:\n"
                    f"{prompt_package}\n\n"
                    "Current draft:\n"
                    f"{current_report}"
                ),
            },
        ],
        max_completion_tokens=max_output_tokens,
    ))
    return extract_text_from_chat_completion(response)


def generate_missing_frontier_sections(
    client: Any,
    prompt_package: str,
    current_report: str,
    missing_headings: list[str],
    model: str,
    output_format: str,
    max_output_tokens: int,
) -> str:
    format_instruction = "markdown"
    if output_format == "html":
        format_instruction = "semantic HTML with no style attributes"

    missing_heading_list = "\n".join(f"- {heading}" for heading in missing_headings)
    response = _retry_call(lambda: client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "developer",
                "content": (
                    "You are completing a frontier possibilities report that was truncated before its final required sections. "
                    "Return only the missing sections, using exactly the required headings and no extra preamble."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Write only these missing sections in {format_instruction}:\n"
                    f"{missing_heading_list}\n\n"
                    f"{FRONTIER_SECTION_BUDGET_GUIDANCE} "
                    "Keep the output concise, grounded, and internally consistent with the existing report. "
                    "Do not restate earlier sections. Do not prefix sections or paragraphs with 'Analysis:'. "
                    "Do not fabricate products, partnerships, financial figures, adoption statistics, or regulatory claims.\n\n"
                    "Prompt package:\n"
                    f"{prompt_package}\n\n"
                    "Existing report:\n"
                    f"{current_report}"
                ),
            },
        ],
        max_completion_tokens=max_output_tokens,
    ))
    return extract_text_from_chat_completion(response)


def append_missing_frontier_sections(
    current_report: str,
    missing_sections: str,
    output_format: str,
) -> str:
    if output_format != "html":
        return current_report.rstrip() + "\n\n" + missing_sections.strip()

    report = current_report.rstrip()
    additions = missing_sections.strip()

    if not additions:
        return report

    if "<html" not in additions.lower():
        additions = normalize_html_output(additions)

    body_match = re.search(r"(?is)<body[^>]*>(.*)</body>", additions)
    body_content = body_match.group(1).strip() if body_match else additions

    closing_body = re.search(r"(?is)</body>\s*</html>\s*$", report)
    if closing_body:
        insertion_point = closing_body.start()
        return report[:insertion_point] + body_content + "\n</body></html>"

    closing_html = re.search(r"(?is)</html>\s*$", report)
    if closing_html:
        insertion_point = closing_html.start()
        return report[:insertion_point] + body_content + "\n</html>"

    return report + body_content


def generate_with_responses_api(
    client: Any,
    system_prompt: str,
    sector_adapter: str,
    user_prompt: str,
    model: str,
    max_output_tokens: int,
    output_format: str,
) -> str:
    response = _retry_call(
        lambda: client.responses.create(
            model=model,
            instructions=system_prompt,
            input=build_generation_user_prompt(sector_adapter, user_prompt, output_format),
            max_output_tokens=max_output_tokens,
        )
    )
    return extract_text_from_response(response)


def generate_with_chat_completions(
    client: Any,
    system_prompt: str,
    sector_adapter: str,
    user_prompt: str,
    model: str,
    max_output_tokens: int,
    output_format: str,
) -> str:
    response = _retry_call(
        lambda: client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": build_generation_user_prompt(sector_adapter, user_prompt, output_format),
                },
            ],
            max_completion_tokens=max_output_tokens,
        )
    )
    return extract_text_from_chat_completion(response)


def generate_cross_sector_with_responses_api(
    client: Any,
    system_prompt: str,
    theme_context: str,
    user_prompt: str,
    model: str,
    max_output_tokens: int,
    output_format: str,
) -> str:
    response = _retry_call(
        lambda: client.responses.create(
            model=model,
            instructions=system_prompt,
            input=build_cross_sector_generation_user_prompt(theme_context, user_prompt, output_format),
            max_output_tokens=max_output_tokens,
        )
    )
    return extract_text_from_response(response)


def generate_cross_sector_with_chat_completions(
    client: Any,
    system_prompt: str,
    theme_context: str,
    user_prompt: str,
    model: str,
    max_output_tokens: int,
    output_format: str,
) -> str:
    response = _retry_call(
        lambda: client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": build_cross_sector_generation_user_prompt(theme_context, user_prompt, output_format),
                },
            ],
            max_completion_tokens=max_output_tokens,
        )
    )
    return extract_text_from_chat_completion(response)


def generate_with_fallback(
    *,
    client: Any,
    api_key: str,
    model: str,
    max_output_tokens: int,
    output_format: str,
    system_prompt: str,
    user_prompt: str,
    sector_adapter: str = "",
    theme_context: str = "",
    cross_sector: bool = False,
) -> str:
    errors: list[str] = []
    try:
        if cross_sector:
            return generate_cross_sector_with_responses_api(
                client=client,
                system_prompt=system_prompt,
                theme_context=theme_context,
                user_prompt=user_prompt,
                model=model,
                max_output_tokens=max_output_tokens,
                output_format=output_format,
            )
        return generate_with_responses_api(
            client=client,
            system_prompt=system_prompt,
            sector_adapter=sector_adapter,
            user_prompt=user_prompt,
            model=model,
            max_output_tokens=max_output_tokens,
            output_format=output_format,
        )
    except Exception as exc:
        errors.append(f"Responses API failed: {exc}")
        try:
            fallback_client = get_xai_client(api_key)
            if cross_sector:
                return generate_cross_sector_with_chat_completions(
                    client=fallback_client,
                    system_prompt=system_prompt,
                    theme_context=theme_context,
                    user_prompt=user_prompt,
                    model=model,
                    max_output_tokens=max_output_tokens,
                    output_format=output_format,
                )
            return generate_with_chat_completions(
                client=fallback_client,
                system_prompt=system_prompt,
                sector_adapter=sector_adapter,
                user_prompt=user_prompt,
                model=model,
                max_output_tokens=max_output_tokens,
                output_format=output_format,
            )
        except Exception as fallback_exc:
            errors.append(f"Chat Completions fallback failed: {fallback_exc}")
            raise RuntimeError("\n".join(errors)) from fallback_exc


def grounding_text_for_package(prompt_package: str) -> str:
    chunks: list[str] = []
    for heading in ("Sector Adapter", "Theme Context"):
        try:
            chunks.append(extract_prompt_package_section(prompt_package, heading))
        except RuntimeError:
            continue
    try:
        user_prompt = extract_prompt_package_section(prompt_package, "User Prompt")
    except RuntimeError:
        user_prompt = ""
    ignored = {"none provided.", "none specified.", "none supplied.", "not requested."}
    patterns = (
        r"(?im)^[ \t>*-]*Special instructions:\s*(.+)$",
        r"(?im)^[ \t>*-]*Specific thematic focus, if any:\s*(.+)$",
        r"(?im)^[ \t>*-]*Style notes:\s*(.+)$",
        r"(?is)Additional Source Material or Theme Adapter:\s*(.*)$",
    )
    for pattern in patterns:
        match = re.search(pattern, user_prompt)
        if not match:
            continue
        value = match.group(1).strip()
        if value.casefold() in ignored:
            continue
        chunks.append(value)
    return "\n".join(chunk for chunk in chunks if chunk.strip())


def finalize_generated_report(
    *,
    report: str,
    output_format: str,
    prompt_package: str,
    client: Any,
    model: str,
    max_output_tokens: int,
    source_text: str = "",
    repair_frontier: bool = False,
) -> tuple[str, ClaimGuardResult, list[str]]:
    if output_format == "html":
        report = normalize_html_output(report)
    else:
        report = normalize_markdown_output(report)

    missing_headings: list[str] = []
    if repair_frontier:
        missing_headings = get_missing_frontier_headings(report)
        malformed_html = output_format == "html" and has_malformed_html_artifacts(report)
        if missing_headings or malformed_html:
            try:
                repaired = repair_frontier_report(
                    client=client,
                    prompt_package=prompt_package,
                    current_report=report,
                    model=model,
                    output_format=output_format,
                    max_output_tokens=max_output_tokens,
                )
            except Exception:
                repaired = ""
            if repaired:
                if output_format == "html":
                    report = normalize_html_output(repaired)
                else:
                    report = normalize_markdown_output(repaired)
                missing_headings = get_missing_frontier_headings(report)
        if missing_headings:
            additions = generate_missing_frontier_sections(
                client=client,
                prompt_package=prompt_package,
                current_report=report,
                missing_headings=missing_headings,
                model=model,
                output_format=output_format,
                max_output_tokens=max_output_tokens,
            )
            report = append_missing_frontier_sections(
                current_report=report,
                missing_sections=additions,
                output_format=output_format,
            )
            if output_format == "html":
                report = normalize_html_output(report)
            else:
                report = normalize_markdown_output(report)
            missing_headings = get_missing_frontier_headings(report)

    if output_format == "html" and has_malformed_html_artifacts(report):
        report = repair_common_html_artifacts(report)

    evidence_note = "closing" if is_frontier_prompt_package(prompt_package) else "leading"
    guard = apply_claim_guard(
        report,
        source_text or grounding_text_for_package(prompt_package),
        output_format,
        evidence_note=evidence_note,
    )
    if repair_frontier:
        missing_headings = get_missing_frontier_headings(guard.text)
    return guard.text, guard, missing_headings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a sector report from an assembled prompt package."
    )
    parser.add_argument(
        "--prompt-package",
        required=True,
        type=Path,
        help="Path to the assembled prompt package markdown file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional output file for the generated report. Prints to stdout if omitted.",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Model to use for generation. Defaults to {DEFAULT_MODEL}.",
    )
    parser.add_argument(
        "--output-format",
        choices=["markdown", "html"],
        default=DEFAULT_OUTPUT_FORMAT,
        help=f"Output format for the generated report. Defaults to {DEFAULT_OUTPUT_FORMAT}.",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        help=(
            "Optional maximum output tokens override. "
            f"Defaults to {DEFAULT_MAX_OUTPUT_TOKENS} for investable prompts and "
            f"{FRONTIER_MAX_OUTPUT_TOKENS} for frontier prompts."
        ),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    api_key = get_xai_api_key(default="")
    if not api_key:
        print(
            "XAI_API_KEY must be set to generate a sector report.",
            file=sys.stderr,
        )
        return 1

    try:
        prompt_package = read_text(args.prompt_package)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        prompt_components = parse_prompt_package(prompt_package)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    client = get_xai_client(api_key)
    max_output_tokens = args.max_output_tokens or get_max_output_tokens_for_prompt(prompt_package)

    try:
        report = generate_with_fallback(
            client=client,
            api_key=api_key,
            model=args.model,
            max_output_tokens=max_output_tokens,
            output_format=args.output_format,
            system_prompt=prompt_components["system_prompt"],
            sector_adapter=prompt_components["sector_adapter"],
            user_prompt=prompt_components["user_prompt"],
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    report, guard, missing_headings = finalize_generated_report(
        report=report,
        output_format=args.output_format,
        prompt_package=prompt_package,
        client=client,
        model=args.model,
        max_output_tokens=max_output_tokens,
        repair_frontier=is_frontier_prompt_package(prompt_package),
    )
    if guard.notes:
        print("Citation check: " + " ".join(guard.notes), file=sys.stderr)
    if missing_headings:
        print(
            "Frontier report is missing required headings: " + ", ".join(missing_headings),
            file=sys.stderr,
        )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report.rstrip() + "\n", encoding="utf-8")
    else:
        print(report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
