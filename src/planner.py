"""Planner: the coordination brain. Pure, tested in tests/test_planner.py.

Group auto-remediable findings by target_file. Findings that touch the SAME file
would conflict, so they become ONE sequential chain (stable order). Findings on
independent files become singleton chains that run in PARALLEL. Escalated
findings are set aside for a human.

This is the objective proof of the coordination claim — treat test_planner as the
most important test in the suite.
"""

from __future__ import annotations

from .models import DispatchPlan, Finding, TriageDecision


def build_plan(
    findings: list[Finding], decisions: list[TriageDecision]
) -> DispatchPlan:
    by_id = {d.finding_id: d for d in decisions}

    escalated: list[Finding] = []
    groups: dict[str, list[Finding]] = {}
    order: list[str] = []  # preserve first-seen file order for reproducible chains

    for finding in findings:
        decision = by_id.get(finding.id)
        if decision is None or decision.action == "escalate":
            escalated.append(finding)
            continue
        if finding.target_file not in groups:
            groups[finding.target_file] = []
            order.append(finding.target_file)
        groups[finding.target_file].append(finding)

    chains = [groups[target_file] for target_file in order]
    return DispatchPlan(chains=chains, escalated=escalated)
