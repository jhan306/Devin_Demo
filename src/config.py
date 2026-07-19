"""Configuration: env loading, policy thresholds, mock delay ranges, retry policy.

Every knob lives here so the demo is deterministic-by-default and tweakable
without touching logic. MOCK_MODE=true is the default — no creds required.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:  # .env is convenient locally; a no-op if python-dotenv or the file is absent.
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional
    pass


# Ordinal severity so policy comparisons ("at or below medium") are unambiguous.
SEVERITY_ORDER: dict[str, int] = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def _as_bool(val: str | None, default: bool) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _as_float(val: str | None, default: float) -> float:
    try:
        return float(val) if val is not None else default
    except ValueError:
        return default


def _as_int(val: str | None, default: int) -> int:
    try:
        return int(val) if val is not None else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    # --- Mode ---
    mock_mode: bool

    # --- Devin v3 API (real path only) ---
    # Docs: https://docs.devin.ai/api-reference  (v3, organization-scoped)
    devin_api_base: str
    devin_api_key: str      # service-user token, "cog_" prefix
    devin_org_id: str       # "org-" prefix
    devin_mode: str         # normal | fast | lite | ultra | fusion

    # --- Target repo Devin fixes ---
    fork_repo: str
    target_branch: str

    # --- Mock fleet behaviour ---
    mock_delay_min: float
    mock_delay_max: float

    # --- Policy ---
    # Findings at or below this severity that are NOT runtime-reachable escalate.
    escalate_below_severity: str

    # --- Self-improvement loop ---
    max_retries: int

    # --- Persistence ---
    state_snapshot_path: str


def load() -> Config:
    return Config(
        mock_mode=_as_bool(os.getenv("MOCK_MODE"), True),
        devin_api_base=os.getenv("DEVIN_API_BASE", "https://api.devin.ai/v3").rstrip("/"),
        devin_api_key=os.getenv("DEVIN_API_KEY", ""),
        devin_org_id=os.getenv("DEVIN_ORG_ID", ""),
        devin_mode=os.getenv("DEVIN_MODE", "normal"),
        fork_repo=os.getenv("FORK_REPO", "jhan306/superset"),
        target_branch=os.getenv("TARGET_BRANCH", "demo/staged-cves"),
        mock_delay_min=_as_float(os.getenv("MOCK_DELAY_MIN"), 2.0),
        mock_delay_max=_as_float(os.getenv("MOCK_DELAY_MAX"), 6.0),
        escalate_below_severity=os.getenv("ESCALATE_BELOW_SEVERITY", "medium"),
        max_retries=_as_int(os.getenv("MAX_RETRIES"), 1),
        state_snapshot_path=os.getenv("STATE_SNAPSHOT_PATH", "data/state.json"),
    )


CONFIG = load()
