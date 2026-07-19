"""Domain models (pydantic v2). Fields are minimal but sufficient for the demo.

The gate inspects only OBJECTIVE, machine-checkable evidence on SessionResult
(resolved_version, covered) — never the agent's own prose. That is deliberate:
a gate that trusts the worker's self-report is no gate.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["low", "medium", "high", "critical"]
Action = Literal["auto", "escalate"]
Tier = Literal["clean", "breaking"]
Playbook = Literal["secure-dependency-upgrade", "breaking-change-remediation"]
SessionStatus = Literal[
    "queued", "running", "verifying", "passed", "rejected", "escalated"
]
ResultStatus = Literal["success", "bad"]


class Finding(BaseModel):
    """One security finding from the (mocked) scanner feed."""

    id: str
    package: str
    current_version: str          # the staged, vulnerable version pinned in the fork
    target_version: str           # the safe version Devin must land
    cve_id: Optional[str] = None
    severity: Severity
    target_file: str              # primary file a fix touches -> drives conflict detection
    tier_hint: Optional[Literal["auto-remediable", "breaking-risk"]] = None
    description: str = ""
    runtime_reachable: bool = True
    # Mock-only hint: "bad" makes the mock worker return a gate-failing result.
    mock_outcome: Literal["good", "bad"] = "good"
    # Optional real PR link shown on the dashboard for this finding (overrides the
    # mock's generated link). Set to a genuine PR to click through during a demo.
    pr_url: Optional[str] = None


class TriageDecision(BaseModel):
    finding_id: str
    action: Action
    tier: Tier
    playbook: Optional[Playbook] = None
    reason: str                   # human-readable, surfaced on the dashboard


class DispatchPlan(BaseModel):
    """chains: each inner list is a SEQUENTIAL chain (same target_file);
    the outer list runs in PARALLEL. escalated: findings handed to a human."""

    chains: list[list[Finding]] = Field(default_factory=list)
    escalated: list[Finding] = Field(default_factory=list)


class SessionResult(BaseModel):
    """What a Devin session (mock or real) returns to the orchestrator."""

    finding_id: str
    status: ResultStatus
    pr_url: Optional[str] = None
    # Objective evidence the gate checks:
    resolved_version: Optional[str] = None   # what the lockfile actually resolves to
    covered: bool = False                    # changed call sites exercised by a test
    raw: dict = Field(default_factory=dict)


class GateResult(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)


class Attempt(BaseModel):
    """One dispatch attempt for a finding (self-improvement loop makes >1)."""

    n: int
    result_status: ResultStatus
    gate_passed: bool
    reasons: list[str] = Field(default_factory=list)


class SessionState(BaseModel):
    """Live, mutable state for one finding — the dashboard renders these."""

    finding_id: str
    package: str = ""
    severity: Optional[Severity] = None
    target_file: str = ""
    status: SessionStatus = "queued"
    tier: Optional[Tier] = None
    playbook: Optional[Playbook] = None
    triage_reason: str = ""
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    pr_url: Optional[str] = None
    gate_reasons: list[str] = Field(default_factory=list)
    retry_count: int = 0
    learnings: list[str] = Field(default_factory=list)
    attempts: list[Attempt] = Field(default_factory=list)


class Metric(BaseModel):
    finding_id: str
    detected_at: float
    resolved_at: Optional[float] = None
    outcome: str = "pending"      # pending | passed | rejected | escalated
    tier: Optional[Tier] = None
