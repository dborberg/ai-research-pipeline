"""Shared labels and defaults for the AI Signal Command Center."""

from __future__ import annotations

from scripts.frontier_mode import (
    FRONTIER_DEFAULT_TIME_HORIZON,
    INVESTABLE_DEFAULT_TIME_HORIZON,
    default_time_horizon_for_mode,
)

DEFAULT_AUDIENCE = "financial advisors and investment professionals"
DEFAULT_TIME_HORIZON = INVESTABLE_DEFAULT_TIME_HORIZON
API_KEY_MISSING_MESSAGE = (
    "XAI_API_KEY is not set. Add it to the environment or a local .env file. "
    "Stored dashboard clusters still load. Sector reports, runtime clustering, and weekly replay "
    "stay unavailable until a key is present."
)
API_KEY_READY_MESSAGE = "xAI key loaded from the environment or .env."
WORKSPACE_OPTIONS = [
    "Signal Dashboard",
    "Sector Report Launcher",
    "Weekly Replay Launcher",
    "Saved Reports",
]
CROSS_SECTOR_AI_LENS_OPTIONS = [
    "Gen AI as Primary Driver",
    "Gen AI as Important Accelerator",
    "Gen AI as Supporting Factor",
    "Do Not Force Gen AI",
]
CROSS_SECTOR_TIME_HORIZON_OPTIONS = [
    "1–3 years",
    "3–7 years",
    "7+ years",
    "Full stack",
]
CROSS_SECTOR_AUDIENCE_OPTIONS = [
    "Financial advisors",
    "Clients",
    "Mutual fund wholesalers",
    "Internal CPM",
]
CROSS_SECTOR_THEME_PRESETS = [
    "Custom",
    "Space Economy",
    "What if we are wrong about Gen AI",
    "What if we are right about Gen AI",
    "Defense Modernization",
    "Power Grid Modernization",
    "Robotics and Autonomy",
]
REPORT_MODE_SUFFIXES = [
    "frontier_possibilities",
    "investment_implications",
    "realistic_investable_impact",
    "combined",
]
