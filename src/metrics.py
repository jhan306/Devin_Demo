"""Metrics store: in-memory state + JSON snapshot + read helpers for the dashboard.

Single asyncio thread drives this, so no locking is needed. The store owns
timestamps (set_status stamps them) and derives the run-level analytics the VP
cares about: MTTR, throughput, peak concurrency, gate pass-rate, and — the
fan-out money metric — wall-clock vs. a one-at-a-time sequential baseline.
"""

from __future__ import annotations

import json
import os
import time
from statistics import median
from typing import Optional

from .config import CONFIG
from .models import Finding, Metric, SessionState, TriageDecision

_ACTIVE = {"queued", "running", "verifying"}
_ON_MACHINE = {"running", "verifying"}  # counts toward live concurrency


class MetricsStore:
    def __init__(self, snapshot_path: str = CONFIG.state_snapshot_path) -> None:
        self.run_id: Optional[str] = None
        self.detected_at: Optional[float] = None
        self.states: dict[str, SessionState] = {}
        self.metrics: dict[str, Metric] = {}
        self.learnings: list[str] = []
        self._peak_concurrency = 0
        self._snapshot_path = snapshot_path

    # -- lifecycle -----------------------------------------------------------
    def start_run(self, run_id: str) -> None:
        self.run_id = run_id
        self.detected_at = time.time()
        self.states = {}
        self.metrics = {}
        self.learnings = []
        self._peak_concurrency = 0

    def init_finding(self, finding: Finding, decision: TriageDecision) -> None:
        self.states[finding.id] = SessionState(
            finding_id=finding.id,
            package=finding.package,
            severity=finding.severity,
            target_file=finding.target_file,
            status="queued",
            tier=decision.tier,
            playbook=decision.playbook,
            triage_reason=decision.reason,
        )
        self.metrics[finding.id] = Metric(
            finding_id=finding.id,
            detected_at=self.detected_at or time.time(),
            tier=decision.tier,
        )

    # -- mutations -----------------------------------------------------------
    def set_status(self, finding_id: str, status: str) -> None:
        s = self.states[finding_id]
        now = time.time()
        if status == "running" and s.started_at is None:
            s.started_at = now
        if status in {"passed", "rejected", "escalated"}:
            s.ended_at = now
            m = self.metrics.get(finding_id)
            if m and m.resolved_at is None:
                m.resolved_at = now
                m.outcome = status
        s.status = status  # type: ignore[assignment]
        self._recompute_peak()

    def merge(self, finding_id: str, **fields) -> None:
        s = self.states[finding_id]
        for key, value in fields.items():
            setattr(s, key, value)

    def add_learning(self, finding_id: str, text: str) -> None:
        s = self.states[finding_id]
        if text not in s.learnings:
            s.learnings.append(text)
        entry = f"[{finding_id}] {text}"
        if entry not in self.learnings:
            self.learnings.append(entry)

    def _recompute_peak(self) -> None:
        active = sum(1 for s in self.states.values() if s.status in _ON_MACHINE)
        self._peak_concurrency = max(self._peak_concurrency, active)

    # -- reads ---------------------------------------------------------------
    def aggregates(self) -> dict:
        states = list(self.states.values())
        passed = [s for s in states if s.status == "passed"]
        rejected = [s for s in states if s.status == "rejected"]
        escalated = [s for s in states if s.status == "escalated"]
        in_flight = [s for s in states if s.status in _ACTIVE]
        dispatched = [s for s in states if s.started_at is not None]

        # Per-session active durations (what one worker would spend serially).
        durations = [
            s.ended_at - s.started_at
            for s in states
            if s.started_at is not None and s.ended_at is not None
        ]
        # MTTR = detection -> resolution, per resolved finding.
        mttrs = [
            s.ended_at - self.detected_at
            for s in states
            if s.ended_at is not None and self.detected_at is not None
        ]
        ended = [s.ended_at for s in states if s.ended_at is not None]
        wall_clock = (max(ended) - self.detected_at) if ended and self.detected_at else 0.0
        sequential_baseline = sum(durations)
        time_saved = max(0.0, sequential_baseline - wall_clock)
        speedup = (sequential_baseline / wall_clock) if wall_clock > 0 else 0.0
        throughput = (len(passed) / (wall_clock / 60)) if wall_clock > 0 else 0.0
        total_retries = sum(s.retry_count for s in states)

        def r(x: float) -> float:
            return round(x, 2)

        return {
            "counts": {
                "total": len(states),
                "passed": len(passed),
                "rejected": len(rejected),
                "escalated": len(escalated),
                "in_flight": len(in_flight),
            },
            "median_mttr_s": r(median(mttrs)) if mttrs else 0.0,
            "wall_clock_s": r(wall_clock),
            "sequential_baseline_s": r(sequential_baseline),
            "time_saved_s": r(time_saved),
            "speedup_x": r(speedup),
            "throughput_per_min": r(throughput),
            "peak_concurrency": self._peak_concurrency,
            "gate_pass_rate": r(len(passed) / len(dispatched)) if dispatched else 0.0,
            "total_retries": total_retries,
            "per_finding_mttr_s": {
                s.finding_id: r(s.ended_at - self.detected_at)
                for s in states
                if s.ended_at is not None and self.detected_at is not None
            },
        }

    def snapshot(self) -> dict:
        pool = [self.states[k].model_dump() for k in sorted(self.states)]
        return {
            "run_id": self.run_id,
            "mock_mode": CONFIG.mock_mode,
            "fork_repo": CONFIG.fork_repo,
            "target_branch": CONFIG.target_branch,
            "detected_at": self.detected_at,
            "pool": pool,
            "learnings": self.learnings,
            "metrics": self.aggregates(),
        }

    def flush(self) -> None:
        path = self._snapshot_path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.snapshot(), fh, indent=2)


# Process-wide store the API and orchestrator share.
STORE = MetricsStore()
