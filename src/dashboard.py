"""Dashboard: server-rendered HTML pool view (auto-refreshing).

Framed as the VP's three questions — FAST / ACCURATE / SAFE — plus a live pool
strip and a self-improvement LEARNINGS panel. Pure f-strings, no template engine.
"""

from __future__ import annotations

from html import escape

STATUS_COLORS = {
    "queued": "#6b7280",
    "running": "#2563eb",
    "verifying": "#d97706",
    "passed": "#16a34a",
    "rejected": "#dc2626",
    "escalated": "#7c3aed",
}

_CSS = """
* { box-sizing: border-box; }
body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
       margin: 0; background: #0f172a; color: #e2e8f0; }
.wrap { max-width: 1100px; margin: 0 auto; padding: 24px; }
h1 { font-size: 22px; margin: 0 0 4px; }
.sub { color: #94a3b8; font-size: 13px; margin-bottom: 16px; }
.banner { display: inline-block; padding: 3px 10px; border-radius: 999px;
          font-size: 12px; font-weight: 600; }
.mock { background: #1e293b; color: #fbbf24; border: 1px solid #fbbf24; }
.live { background: #052e16; color: #4ade80; border: 1px solid #4ade80; }
table { width: 100%; border-collapse: collapse; margin: 8px 0 4px; }
th, td { text-align: left; padding: 8px 10px; font-size: 13px;
         border-bottom: 1px solid #1e293b; }
th { color: #94a3b8; font-weight: 600; text-transform: uppercase; font-size: 11px; }
.badge { padding: 2px 9px; border-radius: 999px; color: #fff; font-size: 11px;
         font-weight: 700; text-transform: uppercase; letter-spacing: .04em; }
.cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px;
         margin: 18px 0; }
.card { background: #111827; border: 1px solid #1f2937; border-radius: 12px;
        padding: 14px 16px; }
.card h2 { font-size: 13px; margin: 0 0 10px; color: #cbd5e1;
           text-transform: uppercase; letter-spacing: .06em; }
.kpi { font-size: 26px; font-weight: 700; }
.kpi small { font-size: 13px; color: #94a3b8; font-weight: 400; }
.row2 { display: flex; justify-content: space-between; font-size: 13px;
        padding: 3px 0; color: #cbd5e1; }
.muted { color: #64748b; }
.reason { font-size: 12px; color: #cbd5e1; padding: 4px 0;
          border-bottom: 1px solid #1e293b; }
.learn { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
         font-size: 12px; color: #a5b4fc; padding: 3px 0; }
a { color: #60a5fa; }
.legend { font-size: 12px; color: #64748b; margin-top: 2px; }
.file { font-family: ui-monospace, Menlo, monospace; font-size: 12px; color: #94a3b8; }
"""


def _badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#6b7280")
    return f'<span class="badge" style="background:{color}">{escape(status)}</span>'


def _fmt_s(v) -> str:
    try:
        return f"{float(v):.1f}s"
    except (TypeError, ValueError):
        return "—"


def _pool_rows(pool: list[dict]) -> str:
    rows = []
    for s in pool:
        pr = s.get("pr_url")
        pr_cell = (
            f'<a href="{escape(pr)}" target="_blank" rel="noopener">PR</a>'
            if pr else '<span class="muted">—</span>'
        )
        retry = s.get("retry_count", 0)
        retry_cell = f'↻{retry}' if retry else ""
        rows.append(
            "<tr>"
            f"<td><b>{escape(s['finding_id'])}</b></td>"
            f"<td>{escape(s.get('package',''))}</td>"
            f"<td>{escape(str(s.get('severity','')))}</td>"
            f"<td>{escape(str(s.get('tier') or ''))}</td>"
            f"<td class='file'>{escape(s.get('target_file',''))}</td>"
            f"<td>{_badge(s.get('status','queued'))} <span class='muted'>{retry_cell}</span></td>"
            f"<td>{pr_cell}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _safe_panel(pool: list[dict]) -> str:
    items = []
    for s in pool:
        reasons = []
        if s.get("triage_reason"):
            reasons.append(f"triage: {s['triage_reason']}")
        for gr in s.get("gate_reasons", []):
            reasons.append(f"gate: {gr}")
        detail = "<br>".join(escape(r) for r in reasons) or '<span class="muted">—</span>'
        items.append(
            f'<div class="reason"><b>{escape(s["finding_id"])} '
            f'{escape(s.get("package",""))}</b> — {_badge(s.get("status","queued"))}'
            f'<br>{detail}</div>'
        )
    return "\n".join(items)


def render(snap: dict) -> str:
    pool = snap.get("pool", [])
    m = snap.get("metrics", {})
    counts = m.get("counts", {})
    mode = "live" if snap.get("mock_mode") is False else "mock"
    banner_cls = "live" if mode == "live" else "mock"
    banner_txt = "LIVE (real Devin API)" if mode == "live" else "MOCK FLEET · real coordination layer"

    pr_links = [
        f'<a href="{escape(s["pr_url"])}" target="_blank" rel="noopener">{escape(s["finding_id"])}</a>'
        for s in pool
        if s.get("pr_url") and s.get("status") == "passed"
    ]
    learnings = snap.get("learnings", [])
    learn_html = "\n".join(f'<div class="learn">{escape(x)}</div>' for x in learnings) \
        or '<span class="muted">No learnings yet.</span>'

    fast = f"""
      <div class="card">
        <h2>FAST — time to remediate</h2>
        <div class="kpi">{_fmt_s(m.get('median_mttr_s'))} <small>median MTTR</small></div>
        <div class="row2"><span>Wall-clock (fan-out)</span><b>{_fmt_s(m.get('wall_clock_s'))}</b></div>
        <div class="row2"><span>Sequential baseline</span><b>{_fmt_s(m.get('sequential_baseline_s'))}</b></div>
        <div class="row2"><span>Time saved</span><b style="color:#4ade80">{_fmt_s(m.get('time_saved_s'))} ({m.get('speedup_x',0)}×)</b></div>
        <div class="row2"><span>Throughput</span><b>{m.get('throughput_per_min',0)}/min</b></div>
        <div class="row2"><span>Peak concurrency</span><b>{m.get('peak_concurrency',0)} sessions</b></div>
      </div>"""

    accurate = f"""
      <div class="card">
        <h2>ACCURATE — outcomes</h2>
        <div class="kpi" style="color:#16a34a">{counts.get('passed',0)} <small>passed</small></div>
        <div class="row2"><span>Rejected by gate</span><b style="color:#f87171">{counts.get('rejected',0)}</b></div>
        <div class="row2"><span>Escalated to human</span><b style="color:#c4b5fd">{counts.get('escalated',0)}</b></div>
        <div class="row2"><span>In flight</span><b>{counts.get('in_flight',0)}</b></div>
        <div class="row2"><span>Gate pass-rate</span><b>{m.get('gate_pass_rate',0)}</b></div>
        <div class="row2"><span>PRs</span><b>{' '.join(pr_links) or '—'}</b></div>
      </div>"""

    safe = f"""
      <div class="card">
        <h2>SAFE — every decision, on the record</h2>
        {_safe_panel(pool)}
      </div>"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="1">
<title>Devin Fan-Out — CVE Remediation</title><style>{_CSS}</style></head>
<body><div class="wrap">
  <h1>Devin Fan-Out — Coordinated CVE Remediation</h1>
  <div class="sub">
    <span class="banner {banner_cls}">{banner_txt}</span>
    &nbsp; run <code>{escape(str(snap.get('run_id') or '—'))}</code>
    &nbsp; target <code>{escape(str(snap.get('fork_repo')))}@{escape(str(snap.get('target_branch')))}</code>
  </div>

  <h2 style="font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:#cbd5e1">Live pool</h2>
  <table>
    <tr><th>ID</th><th>Package</th><th>Sev</th><th>Tier</th><th>Target file</th><th>Status</th><th>PR</th></tr>
    {_pool_rows(pool)}
  </table>
  <div class="legend">Rows sharing a target file are sequenced (same-file conflict); independent files run in parallel.</div>

  <div class="cards">{fast}{accurate}{safe}</div>

  <div class="card">
    <h2>SELF-IMPROVEMENT — learnings captured this run</h2>
    {learn_html}
  </div>
</div></body></html>"""
