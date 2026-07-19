"""Gate rejection test — a gate that only ever passes is no gate.

Asserts a good result passes, F6's crafted-bad result is rejected with a reason,
and the breaking tier's stricter coverage check actually bites.
"""

from src.gate import verify
from src.models import Finding, SessionResult


def _finding(**overrides) -> Finding:
    base = dict(
        id="X", package="pkg", current_version="1.0.0", target_version="2.0.0",
        severity="high", target_file="requirements/base.txt",
    )
    base.update(overrides)
    return Finding(**base)


def test_clean_good_result_passes():
    f = _finding(id="F1", package="flask-cors", target_version="5.0.0")
    r = SessionResult(finding_id="F1", status="success",
                      pr_url="https://github.com/jhan306/superset/pull/101",
                      resolved_version="5.0.0")
    g = verify(f, r, tier="clean")
    assert g.passed
    assert g.reasons == []


def test_bad_result_is_rejected_with_reason():
    # F6: mock fix does not actually resolve to the target version.
    f = _finding(id="F6", package="Pillow", target_version="11.0.0")
    r = SessionResult(finding_id="F6", status="bad",
                      pr_url="https://github.com/jhan306/superset/pull/106",
                      resolved_version="10.2.0")
    g = verify(f, r, tier="clean")
    assert not g.passed
    assert any("expected 11.0.0" in reason for reason in g.reasons)


def test_missing_pr_is_rejected():
    f = _finding(target_version="5.0.0")
    r = SessionResult(finding_id="X", status="success", pr_url=None,
                      resolved_version="5.0.0")
    g = verify(f, r, tier="clean")
    assert not g.passed
    assert any("pull request" in reason for reason in g.reasons)


def test_breaking_tier_requires_coverage():
    f = _finding(id="F2", package="marshmallow", target_version="4.3.0")
    resolved_ok = dict(finding_id="F2", status="success",
                       pr_url="https://github.com/jhan306/superset/pull/102",
                       resolved_version="4.3.0")
    # Resolves correctly but changed sites are not covered -> rejected.
    g_uncovered = verify(f, SessionResult(covered=False, **resolved_ok), tier="breaking")
    assert not g_uncovered.passed
    assert any("test" in reason for reason in g_uncovered.reasons)
    # Same result WITH coverage -> passes.
    g_covered = verify(f, SessionResult(covered=True, **resolved_ok), tier="breaking")
    assert g_covered.passed
