"""Triage: a pure routing decision per finding. Tested in tests/test_triage.py.

Honest framing: the risk signal comes from the finding metadata (severity,
runtime-reachability, tier_hint) - the orchestrator does NOT re-derive
senior-engineer risk judgment from scratch. The value here is the routing +
gating + sequencing built on top of that signal, not reinventing that judgment.
"""

from __future__ import annotations

from .config import CONFIG, SEVERITY_ORDER
from .models import Finding, TriageDecision


def triage(finding: Finding) -> TriageDecision:
    """Route a finding. Rules are applied in order (first match wins)."""

    below_threshold = (
        SEVERITY_ORDER[finding.severity]
        < SEVERITY_ORDER[CONFIG.escalate_below_severity]
    )

    # Rule 1: below-threshold severity AND not runtime-reachable -> escalate.
    if below_threshold and not finding.runtime_reachable:
        return TriageDecision(
            finding_id=finding.id,
            action="escalate",
            tier="clean",
            playbook=None,
            reason=(
                f"{finding.severity} severity, not runtime-reachable "
                "- below auto-remediation threshold, queued for human review"
            ),
        )

    # Rule 2: breaking-risk -> auto-remediate, but on the breaking tier/playbook.
    if finding.tier_hint == "breaking-risk":
        return TriageDecision(
            finding_id=finding.id,
            action="auto",
            tier="breaking",
            playbook="breaking-change-remediation",
            reason=(
                f"{finding.package} {finding.current_version} -> "
                f"{finding.target_version}: breaking API change - routed to the "
                "breaking-change playbook with the stricter gate"
            ),
        )

    # Rule 3: clean, self-contained bump.
    return TriageDecision(
        finding_id=finding.id,
        action="auto",
        tier="clean",
        playbook="secure-dependency-upgrade",
        reason=(
            f"{finding.package} {finding.current_version} -> "
            f"{finding.target_version}: self-contained bump - routed to "
            "secure-dependency-upgrade"
        ),
    )
