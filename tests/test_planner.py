"""Conflict-sequencing test — the objective proof of the coordination claim.

Given the staged batch: F2 and F3 share superset/charts/schemas.py, so they MUST
land in one sequential chain in order; F1/F4/F6 touch distinct files and must be
separate (parallelizable) chains; F5 is escalated out of the plan entirely.
"""

from src.models import Finding
from src.planner import build_plan
from src.triage import triage


def _batch() -> list[Finding]:
    return [
        Finding(id="F1", package="flask-cors", current_version="4.0.1",
                target_version="5.0.0", severity="high",
                target_file="requirements/base.txt", tier_hint="auto-remediable"),
        Finding(id="F2", package="marshmallow", current_version="3.20.1",
                target_version="4.3.0", severity="high",
                target_file="superset/charts/schemas.py", tier_hint="breaking-risk"),
        Finding(id="F3", package="marshmallow-union", current_version="0.1.15",
                target_version="0.1.15.post1", severity="high",
                target_file="superset/charts/schemas.py", tier_hint="breaking-risk"),
        Finding(id="F4", package="tqdm", current_version="4.66.0",
                target_version="4.67.1", severity="medium",
                target_file="requirements/development.txt", tier_hint="auto-remediable"),
        Finding(id="F5", package="pygments", current_version="2.14.0",
                target_version="2.19.0", severity="low",
                target_file="requirements/base.txt", tier_hint="auto-remediable",
                runtime_reachable=False),
        Finding(id="F6", package="Pillow", current_version="10.1.0",
                target_version="11.0.0", severity="high",
                target_file="pyproject.toml", tier_hint="auto-remediable",
                mock_outcome="bad"),
    ]


def _plan():
    findings = _batch()
    decisions = [triage(f) for f in findings]
    return build_plan(findings, decisions)


def test_conflicting_findings_share_one_sequential_chain_in_order():
    plan = _plan()
    schema_chains = [
        c for c in plan.chains
        if all(f.target_file == "superset/charts/schemas.py" for f in c)
    ]
    assert len(schema_chains) == 1, "F2 and F3 must be in exactly one chain"
    ids = [f.id for f in schema_chains[0]]
    assert ids == ["F2", "F3"], "conflicting fixes must be sequenced F2 -> F3"


def test_independent_findings_are_separate_parallel_chains():
    plan = _plan()
    singleton_ids = {c[0].id for c in plan.chains if len(c) == 1}
    assert {"F1", "F4", "F6"} <= singleton_ids
    # Four chains total: [F1] [F2->F3] [F4] [F6].
    assert len(plan.chains) == 4


def test_escalated_finding_is_excluded_from_chains():
    plan = _plan()
    assert [f.id for f in plan.escalated] == ["F5"]
    planned_ids = {f.id for chain in plan.chains for f in chain}
    assert "F5" not in planned_ids
