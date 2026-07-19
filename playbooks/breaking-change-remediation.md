# Playbook: Breaking-Change Remediation (breaking tier)

**When:** a `breaking-risk` finding where the upgrade changes the public API the
repo depends on. This is agent work: it requires reasoning over call sites, not a
number bump. The harder tier gets the **stricter** gate, not a softer one.

**Goal:** land the safe version AND migrate the call sites AND prove the changed
paths are exercised by a test — then open a PR. Do not merge.

## marshmallow 3 -> 4 — the REAL breaking changes to handle
Verified against marshmallow's own upgrade guide. Check each against the code:
- `Schema.context` was **removed** — pass context via `contextvars.ContextVar`
  (the experimental `Context` wrapper) instead of `schema.context = {...}`.
- The `ordered` Meta option was **removed** *because dict/field order is already
  preserved by default in 4.x*. Do **not** set `Meta.ordered = True` — it no
  longer exists (order needs no option).
- The `pass_many` argument to `@pre_load` / `@post_load` / `@pre_dump` /
  `@post_dump` was **renamed to `pass_collection`** (behavior unchanged).
- Instantiating the **base `Field` directly now errors** (warned since 3.24) —
  use a concrete field such as `fields.String()`.

> Get the version history right on camera. Do **not** claim `strict` or
> `json_module` -> `render_module` changed in 4 — both were **marshmallow 3.0**
> changes. And field order is the default in 4, not something you must turn on.

## Steps
1. Check out `{FORK_REPO}` at branch `{TARGET_BRANCH}`.
2. Upgrade `{package}` to **`{target_version}`** in `{target_file}` (and, for a
   pip-compiled repo, the `.in` source + recompiled lockfile).
3. Migrate every affected call site in `{target_file}` per the list above.
4. Add or extend a test that exercises the **changed** code path (serialization /
   deserialization through the migrated schema). The gate requires this coverage.
5. Open a PR titled `fix(deps): {package} {current_version} -> {target_version} (breaking)`.
   Do not merge. Summarize the migration.

## Gate contract (must pass — stricter than clean tier)
1. The lockfile resolves `{package}` to `{target_version}`.
2. An objective machine check shows the changed call sites are **covered** by a
   test hitting the new path (not the agent's self-assessment).
