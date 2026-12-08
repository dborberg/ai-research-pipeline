"""Persist a few Streamlit widget values between launches."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st


def load_ui_state(path: Path) -> dict[str, str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(key): str(value) for key, value in payload.items()}


def save_ui_state(path: Path, updates: dict[str, str]) -> None:
    current_state = load_ui_state(path)
    current_state.update(updates)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current_state, indent=2, sort_keys=True), encoding="utf-8")


def restore_widget_value(
    path: Path,
    widget_key: str,
    default_value: str,
    allowed_values: list[str] | None = None,
) -> None:
    if widget_key in st.session_state:
        return
    restored_value = load_ui_state(path).get(widget_key, default_value)
    if allowed_values is not None and restored_value not in allowed_values:
        restored_value = default_value
    st.session_state[widget_key] = restored_value
