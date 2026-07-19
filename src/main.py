"""FastAPI app: the event-driven entry point + observability surface.

    POST /webhook   accept a findings batch, kick off orchestration, return 202
    GET  /dashboard live HTML pool view (auto-refreshing)
    GET  /state     JSON snapshot (demo / debugging)
"""

from __future__ import annotations

import asyncio
import time
import traceback

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict

from . import orchestrator
from .config import CONFIG
from .dashboard import render
from .metrics import STORE
from .models import Finding

app = FastAPI(title="Devin Fan-Out CVE Remediation")


def _spawn(coro) -> asyncio.Task:
    """Run a coroutine in the background, but surface exceptions (create_task
    otherwise swallows them, hiding orchestration errors)."""
    task = asyncio.create_task(coro)

    def _log(t: asyncio.Task) -> None:
        exc = t.exception()
        if exc:
            traceback.print_exception(type(exc), exc, exc.__traceback__)

    task.add_done_callback(_log)
    return task


class WebhookBatch(BaseModel):
    # Accepts data/findings.json verbatim (extra keys like batch_id are ignored).
    model_config = ConfigDict(extra="ignore")
    findings: list[Finding]


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard")


@app.post("/webhook", status_code=202)
async def webhook(batch: WebhookBatch) -> JSONResponse:
    run_id = f"run-{int(time.time())}"
    # Fire-and-track: orchestration runs in the background; the dashboard/state
    # endpoints reflect its live progress.
    _spawn(orchestrator.execute(batch.findings, run_id))
    return JSONResponse(
        status_code=202,
        content={
            "run_id": run_id,
            "accepted": len(batch.findings),
            "mock_mode": CONFIG.mock_mode,
            "dashboard": "/dashboard",
        },
    )


@app.get("/state")
def state() -> JSONResponse:
    return JSONResponse(content=STORE.snapshot())


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    return HTMLResponse(content=render(STORE.snapshot()))
