"""Orchestrator: the async control plane.

Triage -> plan -> dispatch. Independent chains run concurrently via
asyncio.gather; findings that touch the same file are awaited IN ORDER within a
chain (this is where F2 -> F3 sequencing is visible). Each result is checked by
the gate. On a gate rejection the self-improvement loop captures the objection as
a learning and re-dispatches once with that feedback injected, before rejecting
and handing the finding to a human. Every transition is written to the store so
the dashboard shows live motion.
"""

from __future__ import annotations

import asyncio

from .config import CONFIG
from .devin_client import DevinClient, make_client
from .gate import verify
from .metrics import STORE, MetricsStore
from .models import Attempt, Finding, TriageDecision
from .planner import build_plan
from .triage import triage


async def execute(
    findings: list[Finding],
    run_id: str,
    store: MetricsStore = STORE,
    client: DevinClient | None = None,
) -> None:
    client = client or make_client()

    store.start_run(run_id)
    decisions = [triage(f) for f in findings]
    for finding, decision in zip(findings, decisions):
        store.init_finding(finding, decision)
    store.flush()

    plan = build_plan(findings, decisions)
    decision_by_id = {d.finding_id: d for d in decisions}

    # Escalations (triage) are recorded immediately - no session is dispatched.
    for finding in plan.escalated:
        store.add_learning(finding.id, decision_by_id[finding.id].reason)
        store.set_status(finding.id, "escalated")
    store.flush()

    # Fan out: chains run in parallel; within a chain, findings run in order.
    await asyncio.gather(
        *(_run_chain(chain, decision_by_id, store, client) for chain in plan.chains)
    )
    store.flush()


async def _run_chain(
    chain: list[Finding],
    decision_by_id: dict[str, TriageDecision],
    store: MetricsStore,
    client: DevinClient,
) -> None:
    for finding in chain:  # sequential within a chain - the conflict guarantee
        await _run_finding(finding, decision_by_id[finding.id], store, client)


async def _run_finding(
    finding: Finding,
    decision: TriageDecision,
    store: MetricsStore,
    client: DevinClient,
) -> None:
    attempts: list[Attempt] = []
    extra_context = ""
    max_attempts = CONFIG.max_retries + 1

    for n in range(1, max_attempts + 1):

        def on_state(status: str, fid: str = finding.id) -> None:
            store.set_status(fid, status)
            store.flush()

        try:
            result = await client.run_session(
                finding, decision.playbook, on_state=on_state, extra_context=extra_context
            )
        except Exception as exc:  # real-path stall / auth / rate-limit exhaustion
            store.add_learning(finding.id, f"session error: {exc}")
            store.merge(finding.id, retry_count=n - 1)
            store.set_status(finding.id, "escalated")
            store.flush()
            return

        store.set_status(finding.id, "verifying")
        store.merge(finding.id, pr_url=result.pr_url)
        store.flush()

        gate = verify(finding, result, decision.tier)
        attempts.append(
            Attempt(
                n=n,
                result_status=result.status,
                gate_passed=gate.passed,
                reasons=gate.reasons,
            )
        )
        store.merge(
            finding.id,
            attempts=list(attempts),
            gate_reasons=gate.reasons,
            retry_count=n - 1,
        )

        if gate.passed:
            store.set_status(finding.id, "passed")
            store.flush()
            return

        # Self-improvement: capture the gate's objection as a learning and feed it
        # into the next attempt's prompt.
        for reason in gate.reasons:
            store.add_learning(finding.id, f"gate objection: {reason}")
        extra_context = "; ".join(gate.reasons)
        store.flush()

    # Retries exhausted - the objective gate still says no. Reject and hand off.
    store.add_learning(
        finding.id,
        "auto-remediation could not satisfy the gate after retry - handed to human review",
    )
    store.merge(finding.id, retry_count=max_attempts - 1)
    store.set_status(finding.id, "rejected")
    store.flush()
