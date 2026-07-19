"""Standalone: fire ONE real Devin v3 session — the authenticity anchor.

The mock demo proves the coordination layer. This proves the REAL API path: it
dispatches a single genuine Devin session against the fork to fix one staged CVE
(default F1 flask-cors, the simplest), opens a real PR, and prints the result.

Requires, in the environment (or .env):
    MOCK_MODE=false
    DEVIN_API_KEY=cog_...      (service-user token)
    DEVIN_ORG_ID=org-...
    FORK_REPO=jhan306/superset TARGET_BRANCH=demo/staged-cves

Usage:
    python scripts/run_real_session.py --finding F1

NOTE: the builder cannot run this (no creds). It is written against the v3 docs
(https://docs.devin.ai/api-reference) and left for you to fire.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.config import load  # noqa: E402
from src.devin_client import RealDevinClient  # noqa: E402
from src.models import Finding  # noqa: E402
from src.triage import triage  # noqa: E402

FINDINGS = os.path.join(os.path.dirname(__file__), "..", "data", "findings.json")


def _load_findings() -> dict[str, Finding]:
    with open(FINDINGS, encoding="utf-8") as fh:
        return {f["id"]: Finding(**f) for f in json.load(fh)["findings"]}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--finding", default="F1", help="finding id, e.g. F1")
    args = parser.parse_args()

    cfg = load()  # re-read env at call time (in case it changed since import)
    if cfg.mock_mode:
        sys.exit("Refusing to run: set MOCK_MODE=false to fire a REAL session.")
    if not cfg.devin_api_key or not cfg.devin_org_id:
        sys.exit("Set DEVIN_API_KEY (cog_...) and DEVIN_ORG_ID (org-...).")

    findings = _load_findings()
    if args.finding not in findings:
        sys.exit(f"Unknown finding {args.finding}. Choose from {sorted(findings)}.")
    finding = findings[args.finding]
    decision = triage(finding)

    print(
        f"Dispatching REAL Devin session: {finding.id} {finding.package} "
        f"{finding.current_version} -> {finding.target_version} "
        f"on {cfg.fork_repo}@{cfg.target_branch} (playbook: {decision.playbook})"
    )
    client = RealDevinClient(cfg)
    result = await client.run_session(
        finding, decision.playbook, on_state=lambda s: print("  state:", s)
    )
    print("\nResult:")
    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
