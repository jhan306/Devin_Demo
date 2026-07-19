"""Triage routing test — one assertion per branch of triage()."""

from src.models import Finding
from src.triage import triage


def _finding(**overrides) -> Finding:
    base = dict(
        id="X",
        package="pkg",
        current_version="1.0.0",
        target_version="2.0.0",
        severity="high",
        target_file="requirements/base.txt",
        tier_hint="auto-remediable",
        runtime_reachable=True,
    )
    base.update(overrides)
    return Finding(**base)


def test_low_severity_unreachable_escalates():
    # F5: low severity + not runtime-reachable -> human review.
    d = triage(_finding(id="F5", severity="low", runtime_reachable=False))
    assert d.action == "escalate"
    assert d.playbook is None
    assert "human" in d.reason.lower()


def test_low_severity_but_reachable_is_not_escalated():
    # Locks the AND condition: low alone does NOT escalate if it is reachable.
    d = triage(_finding(severity="low", runtime_reachable=True))
    assert d.action == "auto"
    assert d.tier == "clean"


def test_breaking_risk_routes_to_breaking_playbook():
    # F2/F3: breaking-risk -> auto on the breaking tier with the stricter gate.
    d = triage(_finding(id="F2", tier_hint="breaking-risk"))
    assert d.action == "auto"
    assert d.tier == "breaking"
    assert d.playbook == "breaking-change-remediation"


def test_clean_auto_remediable_routes_to_clean_playbook():
    # F1/F4/F6: self-contained bump -> clean tier.
    d = triage(_finding(id="F1", tier_hint="auto-remediable"))
    assert d.action == "auto"
    assert d.tier == "clean"
    assert d.playbook == "secure-dependency-upgrade"
