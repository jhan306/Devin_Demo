# Devin Fan-Out CVE Remediation (demo)

This is a small service that takes a batch of dependency CVE findings and clears
them by running several Devin sessions at once. Independent fixes run in parallel.
Fixes that touch the same file run one after another so they don't collide. Every
fix goes through a verification gate before it counts as done, and anything the
gate rejects gets handed back to a human.

It runs in mock mode by default, so you can demo it without credentials or waiting
on real agents. There is also a real path that calls the Devin API for one live
session, so you can show the real integration working.

## What is real and what is mocked

Worth being clear about this up front:

- The coordination is real. Triage, the parallel and sequential planning, the
  gate, the metrics, and the dashboard are all working code.
- The fleet is mocked by default. In mock mode each Devin session is a stand-in
  that waits a few seconds and returns a canned result. No network calls, no
  credentials, and nothing is changed on GitHub.
- One session can be real. Set MOCK_MODE=false and run the real-session script to
  dispatch a genuine Devin session that opens an actual pull request.

Short version: the coordination layer is real, the fleet is simulated so the demo
is repeatable, and one real session proves the API path.

## The findings it works on

The demo runs against six dependency problems that were deliberately introduced
into a fork of Apache Superset (branch `demo/staged-cves`). They are real,
documented advisories pinned to vulnerable versions on purpose, so Devin has
something genuine to fix.

| id | package | staged version -> fix | advisory | file | severity | role in the demo |
|----|---------|-----------------------|----------|------|----------|------------------|
| F1 | flask-cors | 4.0.1 -> 5.0.0 | CVE-2024-6221 (fixed in 4.0.2) | requirements/base.txt | high | clean fix, and the one used for the real session |
| F2 | marshmallow | 3.20.1 -> 4.3.0 | 3.x end of life, breaking API | superset/charts/schemas.py | high | the hard fix |
| F3 | marshmallow-union | 0.1.15 -> 0.1.15.post1 | compatibility with marshmallow 4 | superset/charts/schemas.py | high | conflicts with F2, so it runs after F2 |
| F4 | tqdm | 4.66.0 -> 4.67.1 | dependency drift | requirements/development.txt | medium | clean fix, runs in parallel |
| F5 | pygments | 2.14.0 -> 2.19.0 | CVE-2022-40896 (low, not reachable) | requirements/base.txt | low | escalated to a human |
| F6 | Pillow | 10.1.0 -> 11.0.0 | CVE-2023-50447 | pyproject.toml | high | the gate rejects it |

The plan the service builds from these: F5 is escalated and never dispatched. The
rest become four chains that run at the same time: [F1], [F2 then F3], [F4], and
[F6]. F2 and F3 both edit `superset/charts/schemas.py`, so they run in order in
one chain. The others each touch a different file, so they run in parallel.

If you talk about the marshmallow upgrade on camera, these are the actual 3 to 4
breaking changes (checked against marshmallow's own upgrade guide):

- `Schema.context` was removed. Use `contextvars` instead.
- The `ordered` Meta option was removed, because field order is already preserved
  by default in 4.x. You do not set `Meta.ordered = True` anymore.
- `pass_many` on the pre/post hooks was renamed to `pass_collection`.
- Instantiating the base `Field` class directly now raises an error.

Do not say `strict` or `json_module` changed in 4. Both of those were 3.0 changes.

## How to run it (Docker)

You need Docker Desktop running. You do not need Python installed.

1. Open a terminal in this folder.

2. Create your env file from the example:

   ```powershell
   Copy-Item .env.example .env
   ```

   MOCK_MODE is true by default, so no credentials are needed.

3. Build and start the service:

   ```powershell
   docker compose up --build -d
   ```

4. Open the dashboard and leave it open. It refreshes once a second:

   ```
   http://localhost:8000/dashboard
   ```

5. Fire the batch of findings:

   ```powershell
   docker compose exec orchestrator python scripts/fire_event.py
   ```

6. Watch the dashboard. To run it again, just fire the batch again.

When you are done:

```powershell
docker compose down
```

## What happens during a run

When you fire the batch, the service reads the six findings and, for each one:

1. Triage. Decide whether to auto-fix it or send it straight to a human. F5 is low
   severity and not reachable at runtime, so it is escalated and no session runs.

2. Plan. Group the rest by the file they touch. F2 and F3 both edit
   `superset/charts/schemas.py`, so they go into one chain and run in order. F1,
   F4, and F6 each touch a different file, so they run in parallel.

3. Run. Each finding gets a Devin session. In mock mode this is simulated with a
   short delay so you can watch sessions overlap.

4. Gate. Check the result. The gate only looks at objective evidence: did the
   lockfile actually move to the target version, and for a breaking change, is the
   changed code covered by a test. It does not trust the agent's own summary.

5. Decide. If the gate passes, the finding is marked done with a PR link. If it
   fails, the service records the reason, retries once with that reason fed back
   in, and if it still fails, marks it rejected and hands it to a human. F6 is set
   up to fail on purpose so you can see the gate reject something.

On the dashboard, each finding moves through queued, running, verifying, and then
passed, rejected, or escalated. There are three panels (speed, accuracy, safety)
and a list of what the system learned from each rejection. A typical run finishes
in under ten seconds and clears four findings in parallel. The metrics compare
that wall-clock time against how long the same work would take one session at a
time.

## Running the tests

```powershell
docker compose run --rm orchestrator python -m pytest -q
```

There are three tests, and they need no external services: triage routing,
conflict sequencing, and gate rejection.

## Running one real Devin session

This dispatches a genuine Devin session that fixes a finding on your fork and opens
a real pull request. You need a few things first:

1. A Devin API key (the org service-user token, starts with `cog_`) and your org
   ID (starts with `org-`).

2. The staged branch pushed to your fork, so Devin can see the vulnerable code:

   ```powershell
   cd ../superset
   git push -u origin demo/staged-cves
   cd ../devin-fanout-demo
   ```

3. Devin connected to your GitHub repo in the Devin app, so it has permission to
   open a PR.

Then edit `.env` and set:

```
MOCK_MODE=false
DEVIN_API_KEY=cog_your_token
DEVIN_ORG_ID=org_your_org
```

And run one session (F1 is the simplest):

```powershell
docker compose run --rm orchestrator python scripts/run_real_session.py --finding F1
```

If you get a 403, the token or org ID is wrong, or the token is not the org
service-user token, or it does not have permission to create sessions.

## How the code is organized

```
devin-fanout-demo/
  docker-compose.yml   Dockerfile   requirements.txt   .env.example
  data/findings.json          the six findings, this is the demo input
  playbooks/                  instructions the fixer follows (clean vs breaking)
  src/
    config.py                 settings read from the environment
    models.py                 the data types
    triage.py                 decide auto-fix vs escalate
    planner.py                group into parallel and sequential chains
    gate.py                   verify a result on objective evidence only
    devin_client.py           mock client, and the real Devin v3 client
    metrics.py                in-memory state, JSON snapshot, run stats
    orchestrator.py           runs the chains, the gate, and the retry loop
    dashboard.py              the HTML page
    main.py                   the web endpoints
  scripts/
    fire_event.py             post the findings to the service
    run_real_session.py       run one real Devin session
  tests/                      triage, planner, gate
```

## Endpoints

- `POST /webhook` takes the findings batch and starts a run.
- `GET /dashboard` is the live page.
- `GET /state` is the same data as JSON.

## A note on honesty

The staged CVEs are real advisories, pinned to vulnerable versions on purpose. The
coordination is real. The fleet is mocked by default so the demo is repeatable, and
one real session proves the API path. Do not present a mocked run as live work.
