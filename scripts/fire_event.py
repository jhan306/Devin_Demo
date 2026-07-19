"""Fire the staged batch at the orchestrator — the live demo trigger.

Usage:
    python scripts/fire_event.py [WEBHOOK_URL]
    # default URL: http://localhost:8000/webhook (override via arg or WEBHOOK_URL)

No local Python? Run it inside the container instead:
    docker compose exec orchestrator python scripts/fire_event.py
"""

from __future__ import annotations

import json
import os
import sys

import httpx

DEFAULT_URL = os.getenv("WEBHOOK_URL", "http://localhost:8000/webhook")
FINDINGS = os.path.join(os.path.dirname(__file__), "..", "data", "findings.json")


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    with open(FINDINGS, encoding="utf-8") as fh:
        batch = json.load(fh)
    resp = httpx.post(url, json=batch, timeout=30.0)
    resp.raise_for_status()
    print(f"POST {url} -> {resp.status_code}")
    print(json.dumps(resp.json(), indent=2))
    print("\nWatch the pool: http://localhost:8000/dashboard")


if __name__ == "__main__":
    main()
