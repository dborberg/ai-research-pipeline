"""Browse reports saved under out/streamlit."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.command_center.constants import REPORT_MODE_SUFFIXES


_REPORT_RE = re.compile(
    r"^report_(?P<body>.+)_(?P<stamp>\d{8}_\d{6})(?P<repaired>_repaired)?\.(?P<ext>html|md)$"
)


@dataclass
class SavedReport:
    report_path: Path
    prompt_path: Path | None
    meta_path: Path
    label: str
    modified: float
    output_format: str
    kind: str
    subject: str
    report_mode: str
    repaired: bool
    validation: dict
    ambition: str = ""
    time_horizon: str = ""


def meta_path_for(report_path: Path) -> Path:
    return report_path.with_suffix(".meta.json")


def prompt_path_for(report_path: Path) -> Path:
    stem = report_path.stem
    if stem.startswith("report_"):
        stem = "prompt_" + stem[len("report_") :]
    if stem.endswith("_repaired"):
        stem = stem[: -len("_repaired")]
    return report_path.with_name(stem + ".md")


def _split_body(body: str) -> tuple[str, str, str]:
    for mode in REPORT_MODE_SUFFIXES:
        suffix = f"_{mode}"
        if body.endswith(suffix):
            subject = body[: -len(suffix)]
            kind = "cross_sector" if subject.startswith("cross_sector_") else "sector"
            if kind == "cross_sector":
                subject = subject[len("cross_sector_") :]
            return kind, subject.replace("_", " "), mode.replace("_", " ")
    return "report", body.replace("_", " "), ""


def _read_meta(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def list_saved_reports(output_dir: Path) -> list[SavedReport]:
    if not output_dir.exists():
        return []
    reports: list[SavedReport] = []
    for path in output_dir.glob("report_*.*"):
        match = _REPORT_RE.match(path.name)
        if match is None or path.suffix.lower() not in {".html", ".md"}:
            continue
        kind, subject, report_mode = _split_body(match.group("body"))
        stamp = datetime.strptime(match.group("stamp"), "%Y%m%d_%H%M%S")
        repaired = bool(match.group("repaired"))
        meta_path = meta_path_for(path)
        meta = _read_meta(meta_path)
        ambition = str(meta.get("ambition") or "")
        time_horizon = str(meta.get("time_horizon") or "")
        prompt_path = prompt_path_for(path)
        if not prompt_path.exists():
            recorded_prompt = str(meta.get("prompt_file") or "")
            prompt_path = output_dir / recorded_prompt if recorded_prompt else None
            if prompt_path is not None and not prompt_path.exists():
                prompt_path = None
        label_subject = subject.strip() or path.stem
        pieces = [stamp.strftime("%Y-%m-%d %H:%M"), label_subject]
        if report_mode:
            pieces.append(report_mode)
        if ambition:
            pieces.append(ambition)
        pieces.append("html" if path.suffix.lower() == ".html" else "markdown")
        if repaired:
            pieces.append("repaired copy")
        reports.append(
            SavedReport(
                report_path=path,
                prompt_path=prompt_path,
                meta_path=meta_path,
                label=" · ".join(pieces),
                modified=path.stat().st_mtime,
                output_format="html" if path.suffix.lower() == ".html" else "markdown",
                kind=kind,
                subject=label_subject,
                report_mode=report_mode,
                repaired=repaired,
                validation=meta.get("validation") if isinstance(meta.get("validation"), dict) else {},
                ambition=ambition,
                time_horizon=time_horizon,
            )
        )
    return sorted(reports, key=lambda item: (item.modified, item.report_path.name), reverse=True)


def write_report_metadata(
    report_path: Path,
    *,
    prompt_path: Path,
    kind: str,
    subject: str,
    report_mode: str,
    output_format: str,
    model: str,
    validation: dict,
    ambition: str = "",
    time_horizon: str = "",
) -> Path:
    meta_path = meta_path_for(report_path)
    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "kind": kind,
        "subject": subject,
        "report_mode": report_mode,
        "output_format": output_format,
        "model": model,
        "report_file": report_path.name,
        "prompt_file": prompt_path.name,
        "validation": validation,
    }
    if ambition:
        payload["ambition"] = ambition
    if time_horizon:
        payload["time_horizon"] = time_horizon
    meta_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return meta_path


def saved_report_metadata_line(report: SavedReport) -> str:
    pieces: list[str] = []
    if report.ambition:
        pieces.append(f"Ambition: {report.ambition}")
    if report.time_horizon:
        pieces.append(f"Time horizon: {report.time_horizon}")
    return " · ".join(pieces)
