"""Devin API fan-out CVE-remediation orchestrator (demo).

The coordination layer (triage -> plan -> dispatch -> gate -> metrics) is real.
The Devin fleet is mocked by default for a deterministic demo; one real Devin
v3 session can be fired via scripts/run_real_session.py to prove the API path.
"""
