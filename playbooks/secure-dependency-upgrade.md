# Playbook: Secure Dependency Upgrade (clean tier)

**When:** an auto-remediable finding whose fix is a self-contained version bump
(no known breaking API changes for how this repo uses the package).

**Goal:** land the safe version, prove it resolves, open a PR — do not merge.

## Steps
1. Check out `{FORK_REPO}` at branch `{TARGET_BRANCH}`.
2. Update the pin for `{package}` from `{current_version}` to **`{target_version}`**
   in `{target_file}`. If the repo uses `pip-compile`, update the `.in` source and
   recompile the matching `.txt` lockfile so both agree.
3. Run the dependency resolver / installer and confirm the lockfile now resolves
   `{package}` to exactly `{target_version}` (this is what the gate checks).
4. Run the existing test suite for any module importing `{package}`.
5. Open a pull request titled `fix(deps): {package} {current_version} -> {target_version} ({cve_id})`.
   Do **not** merge. Link the advisory.

## Gate contract (must pass)
- The lockfile resolves `{package}` to `{target_version}` (objective check).

## Do not
- Do not touch unrelated pins.
- Do not claim success from a prose summary — the gate reads the resolved version.
