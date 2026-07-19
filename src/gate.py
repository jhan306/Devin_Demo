"""Gate: independent verification of a session result. Pure, tested.

The gate reads ONLY objective, machine-checkable evidence on the result
(pr_url, resolved_version, covered) — never the worker's own prose summary.
A gate that trusts the worker's self-report is no gate.

- Clean tier:    the lockfile must resolve the package to the target version.
- Breaking tier: that, PLUS a machine check that the changed call sites are
                 exercised by a test hitting the new path. The harder tier gets
                 the STRICTER check, not a softer one.
"""

from __future__ import annotations

from .models import Finding, GateResult, SessionResult, Tier


def verify(finding: Finding, result: SessionResult, tier: Tier) -> GateResult:
    reasons: list[str] = []

    # A remediation must actually open a PR.
    if not result.pr_url:
        reasons.append("no pull request was opened")

    # Clean-tier check (required for every tier): lockfile resolves to target.
    if result.resolved_version != finding.target_version:
        reasons.append(
            f"lockfile resolves {finding.package} to "
            f"{result.resolved_version or 'unknown'}, "
            f"expected {finding.target_version}"
        )

    # Breaking tier adds the stricter coverage check.
    if tier == "breaking" and not result.covered:
        reasons.append(
            "changed call sites are not exercised by a test hitting the new path"
        )

    return GateResult(passed=len(reasons) == 0, reasons=reasons)
