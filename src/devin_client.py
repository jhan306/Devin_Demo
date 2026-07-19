"""Devin client: one interface, two implementations.

MockDevinClient (default): REAL async concurrency with deterministic-but-varied
per-session delays, so the dashboard shows sessions overlapping in different
states while staying perfectly reproducible for a demo. Honors
`finding.mock_outcome` to craft a gate-passing or gate-failing result, and drives
SessionState transitions (running -> verifying) through an `on_state` callback.

RealDevinClient (MOCK_MODE=false): httpx against the Devin v3 organization API.
Endpoints verified against https://docs.devin.ai/api-reference (v3) on 2026-07-18:

    POST /v3/organizations/{org_id}/sessions               -> create a session
    GET  /v3/organizations/{org_id}/sessions/{devin_id}    -> poll to terminal

Auth: `Authorization: Bearer <cog_... service-user token>`. Response carries
`session_id`, `status` (new|claimed|running|exit|error|suspended|resuming),
`status_detail`, `pull_requests[].pr_url`, and `structured_output`.

The builder cannot run the real path — it is written against the docs and left
for the user to fire ONE session via scripts/run_real_session.py.
"""

from __future__ import annotations

import abc
import asyncio
import hashlib
from typing import Callable, Optional

from .config import CONFIG, Config
from .models import Finding, Playbook, SessionResult

# What we ask a REAL Devin session to emit so the gate has objective evidence to
# read (never the agent's prose). Passed as `structured_output_schema` on create.
STRUCTURED_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "resolved_version": {"type": "string"},
        "covered": {"type": "boolean"},
        "pr_url": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["resolved_version", "covered", "pr_url"],
    "additionalProperties": True,
}

OnState = Optional[Callable[[str], None]]


def _stable_hash(text: str) -> int:
    """Process-stable hash (Python's built-in hash() is salted per run)."""
    return int(hashlib.sha256(text.encode()).hexdigest(), 16)


def _build_prompt(finding: Finding, playbook: Playbook, extra_context: str = "") -> str:
    """The task prompt handed to Devin. Explicit repo/branch/version + guardrails."""
    lines = [
        f"Security remediation for {CONFIG.fork_repo} on branch {CONFIG.target_branch}.",
        f"Playbook: {playbook}.",
        "",
        f"Upgrade `{finding.package}` from {finding.current_version} to "
        f"EXACTLY {finding.target_version} in `{finding.target_file}`"
        + (f" (fixes {finding.cve_id})." if finding.cve_id else "."),
        "If the repo uses pip-compile, update the .in source and recompile the "
        "matching .txt lockfile so both agree.",
    ]
    if playbook == "breaking-change-remediation":
        lines += [
            "This is a BREAKING upgrade: migrate every affected call site in the "
            "target file, and add/extend a test that exercises the changed path.",
        ]
    lines += [
        "Open a pull request. DO NOT merge.",
        "Return structured output with the lockfile-resolved version, whether the "
        "changed call sites are covered by a test, and the PR url.",
    ]
    if extra_context:
        lines += ["", f"Feedback from a prior attempt (address it): {extra_context}"]
    return "\n".join(lines)


class DevinClient(abc.ABC):
    @abc.abstractmethod
    async def run_session(
        self,
        finding: Finding,
        playbook: Playbook,
        on_state: OnState = None,
        extra_context: str = "",
    ) -> SessionResult:
        ...


class MockDevinClient(DevinClient):
    """Simulated worker. The COORDINATION driving it (orchestrator) is real."""

    def __init__(self, config: Config = CONFIG) -> None:
        self._cfg = config

    def _delay(self, finding: Finding) -> float:
        span = max(0.0, self._cfg.mock_delay_max - self._cfg.mock_delay_min)
        frac = (_stable_hash(finding.id) % 1000) / 1000.0
        return self._cfg.mock_delay_min + frac * span

    def _pr_url(self, finding: Finding) -> str:
        # A real PR link on the finding wins (used for the live-proof finding).
        if finding.pr_url:
            return finding.pr_url
        # Otherwise point at the fork's real PR list page rather than a fabricated
        # /pull/N that would 404 if clicked on camera.
        return f"https://github.com/{self._cfg.fork_repo}/pulls"

    async def run_session(
        self,
        finding: Finding,
        playbook: Playbook,
        on_state: OnState = None,
        extra_context: str = "",
    ) -> SessionResult:
        delay = self._delay(finding)
        if on_state:
            on_state("running")
        # ~60% of the time is "running", then flip to "verifying" for the rest, so
        # the dashboard shows a session move through states while others overlap.
        await asyncio.sleep(delay * 0.6)
        if on_state:
            on_state("verifying")
        await asyncio.sleep(delay * 0.4)

        pr_url = self._pr_url(finding)
        if finding.mock_outcome == "bad":
            # Crafted to FAIL the gate deterministically: the lockfile does not
            # actually resolve to the target version. (F6, on camera.)
            return SessionResult(
                finding_id=finding.id,
                status="bad",
                pr_url=pr_url,
                resolved_version=finding.current_version,
                covered=False,
                raw={"note": "mock bad fix: lockfile did not resolve to target"},
            )
        # Good fix: resolves to target, changed sites covered (satisfies the
        # stricter breaking-tier gate too).
        return SessionResult(
            finding_id=finding.id,
            status="success",
            pr_url=pr_url,
            resolved_version=finding.target_version,
            covered=True,
            raw={"note": "mock good fix"},
        )


class RealDevinClient(DevinClient):
    """Live Devin v3 path. Written against the docs; not run by the builder."""

    # Session `status` values that mean the run has stopped.
    TERMINAL_STATUS = {"exit", "error", "suspended"}
    # `status_detail` values that mean "finished / will not progress further".
    TERMINAL_DETAIL = {
        "finished", "error", "inactivity", "usage_limit_exceeded",
        "out_of_credits", "out_of_quota", "payment_declined",
    }

    def __init__(self, config: Config = CONFIG, poll_interval: float = 10.0,
                 max_wait: float = 30 * 60) -> None:
        self._cfg = config
        self._poll_interval = poll_interval
        self._max_wait = max_wait
        self._base = f"{config.devin_api_base}/organizations/{config.devin_org_id}"
        self._headers = {
            "Authorization": f"Bearer {config.devin_api_key}",
            "Content-Type": "application/json",
        }

    async def run_session(
        self,
        finding: Finding,
        playbook: Playbook,
        on_state: OnState = None,
        extra_context: str = "",
    ) -> SessionResult:
        import httpx  # imported lazily so the mock path needs no network stack

        body = {
            "prompt": _build_prompt(finding, playbook, extra_context),
            "repos": [self._cfg.fork_repo],
            "title": f"Fix {finding.package} ({finding.cve_id or 'security'})",
            # Tags double as a client-side idempotency key: a production runner
            # would GET /sessions?tags=<finding.id> first and reuse an open one.
            "tags": ["cve-remediation", finding.id, playbook],
            "devin_mode": self._cfg.devin_mode,
            "structured_output_schema": STRUCTURED_OUTPUT_SCHEMA,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self._base}/sessions", headers=self._headers, json=body
            )
            self._raise_for_status(resp)
            session_id = resp.json()["session_id"]
            if on_state:
                on_state("running")
            session = await self._poll_to_terminal(client, session_id, on_state)
        return self._to_result(finding, session)

    async def _poll_to_terminal(self, client, session_id: str, on_state: OnState):
        import httpx

        waited = 0.0
        url = f"{self._base}/sessions/{session_id}"
        while True:
            resp = await client.get(url, headers=self._headers)
            if resp.status_code == 429:  # rate limited — back off and retry
                await asyncio.sleep(self._poll_interval)
                waited += self._poll_interval
            else:
                self._raise_for_status(resp)
                session = resp.json()
                status = session.get("status")
                detail = session.get("status_detail")
                if status in self.TERMINAL_STATUS or detail in self.TERMINAL_DETAIL:
                    return session
                if on_state and status == "running":
                    on_state("verifying")
                await asyncio.sleep(self._poll_interval)
                waited += self._poll_interval
            if waited >= self._max_wait:
                # Stalled session — surface to the caller, which escalates it.
                raise TimeoutError(
                    f"Devin session {session_id} did not reach a terminal state "
                    f"within {self._max_wait:.0f}s"
                )

    def _to_result(self, finding: Finding, session: dict) -> SessionResult:
        prs = session.get("pull_requests") or []
        pr_url = prs[0].get("pr_url") if prs else None
        out = session.get("structured_output") or {}
        finished_ok = (
            session.get("status") == "exit"
            and session.get("status_detail") in {"finished", None}
        )
        return SessionResult(
            finding_id=finding.id,
            status="success" if finished_ok else "bad",
            pr_url=out.get("pr_url") or pr_url,
            resolved_version=out.get("resolved_version"),
            covered=bool(out.get("covered", False)),
            raw=session,
        )

    @staticmethod
    def _raise_for_status(resp) -> None:
        if resp.status_code in (401, 403):
            raise PermissionError(
                f"Devin API auth failed ({resp.status_code}). Check DEVIN_API_KEY "
                "(cog_ service-user token) and DEVIN_ORG_ID."
            )
        resp.raise_for_status()


def make_client(config: Config = CONFIG) -> DevinClient:
    """Factory: mock by default, real when MOCK_MODE=false."""
    return MockDevinClient(config) if config.mock_mode else RealDevinClient(config)
