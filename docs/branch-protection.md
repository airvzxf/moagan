# Branch protection — moagan

This document describes the GitHub **ruleset** that protects `main`, and the
exact `gh api` commands to add the `required_status_checks` rule once CI is
green.

The rules are the "monitor where everything is green" the team uses to know
whether `main` is safe to ship from.

## Why

Without branch protection, anyone with write access can merge a PR with red
CI. With it, GitHub disables the **Merge** button until:

- all required status checks pass,
- the PR is up to date with `main` (`strict: true`),
- the merge is `squash` or `rebase` (no merge commits),
- all review threads are resolved.

This is the **last** safety net behind T0+T1+T2 (local hooks) and the GitHub
runner (CI).

## Current state — what you already have

`airvzxf/moagan` is public, has `secret_scanning` and `dependabot_security_updates`
enabled, and protects `main` via a **ruleset** named `protect-main`
(id `19743104`, source `Repository`, enforcement `active`, target
`~DEFAULT_BRANCH`).

Verified via:
```bash
gh api /repos/airvzxf/moagan/rulesets  --jq '.[] | {id,name,target,enforcement}'
gh api /repos/airvzxf/moagan/rulesets/19743104  --jq '{name,target,enforcement,rules:[.rules[].type]}'
```

Existing rules in `protect-main`:

| Rule | Status | What it does |
|---|---|---|
| `deletion` | ✓ | Prevents deleting `main`. |
| `non_fast_forward` | ✓ | Prevents force-pushes to `main`. |
| `pull_request` | ✓ | Requires a PR before merging. `required_approving_review_count: 0`, `dismiss_stale_reviews_on_push: true`, `require_code_owner_review: true`, `require_last_push_approval: false`, `required_review_thread_resolution: true`, allowed merge methods: `squash`, `rebase`. |
| `required_linear_history` | ✓ | Enforces linear history. |
| `required_status_checks` | ✓ | The 8 CI contexts from `ci.yml`. *See [Job IDs vs display names](#job-ids-vs-display-names) below.* |
| `required_signatures` | ✓ | Every commit landing on `main` must be GPG-signed. Last-resort enforcement on top of the local `commit.gpgsign=true` config. |
| **`block_force_pushes`** | ✗ skipped | Redundant with `non_fast_forward`; keep the latter only. |
| **`require_last_push_approval`** | ✗ off | Off because the only current maintainer is also the author of every PR. Would need a self-approval that GitHub rejects. Turn on once a second maintainer is added. |
| **`required_approving_review_count > 0`** | ✗ skipped | Single-maintainer repo. Flip to `1` when co-maintainers are added. |

The classic branch-protection endpoint returns HTTP 404
(`/branches/main/protection`) — that endpoint is deprecated in favour of
rulesets. Don't try to apply rules there.

## Job IDs vs display names

The ruleset `required_status_checks` rule uses the human-readable
`name:` of each job as the context string, **not** the `jobs.<id>`
key. The YAML below shows the two layers for each job from
`.github/workflows/ci.yml`:

| Job ID (`jobs.<id>`) | Display name (`name:`) |
|---|---|
| `fmt-check` | `T0 · fmt-check` |
| `guard-deps` | `T0 · guard-deps` |
| `clippy` | `T1 · clippy` |
| `test-tests` | `T2 · cargo test --tests (integration)` |
| `test-lib` | `T2 · cargo test --lib --bins` |
| `test-doc` | `T2 · cargo test --doc` |
| `smoke` | `T3 · make smoke` |
| `e2e` | `T3 · make e2e (local mock pipeline)` |

Note: the `T1 · build (populates cargo cache)` row is no longer in this
table. The job was removed in PR #525 (commit `f6e33a6`, the
`ci(workflows): restructure ci.yml + cache cleanup + bump timeouts`
restructure on 2026-08-16). The PR #397 reference in older revisions
of this section is a misattribution — #397 is the
`ci(perf): fix e2e-network warm-cache build (270s → 80-120s)` perf
fix, unrelated. The consumers now run their own incremental
`cargo build` against the Swatinem/rust-cache `target/` namespace
(the workspace's `target/` is shared across all jobs in the same
workflow via the same cache key).

The `context` strings in the `required_status_checks` JSON block are
the right-hand column. They are case-sensitive and must match what
GitHub renders in the PR's "Checks" tab.

`e2e-network` is intentionally NOT in the required list — it runs only
post-merge on `main` (it's the real-LLM audit, not a PR gate). As of
PR #555 the auto path runs on every push to `main` and carries two
matrix jobs (fast + explore); the heavy `card80` job was extracted
into `e2e-network-card80.yml` (manual dispatch). The per-provider discovery / ignored jobs were extracted from
`e2e-network.yml` on 2026-08-19 (per the `Jobs removed on 2026-08-19`
block at the top of that file) to dedicated manual-only workflows.
As of v0.16.0 (EPIC #851 — drop OpenCode+DeepSeek from CI
infrastructure) all OpenCode + DeepSeek manual-only workflows have
been deleted (`e2e-network-discover-deepseek.yml`,
`test-ignored-deepseek.yml`, plus the OpenCode siblings deleted in
PR #816). See `docs/adr/0008-ci-uses-minimax-only.md`.

The remaining two jobs surface under the following display names and
remain informational — none of them are required status checks:

| Job ID (`jobs.<id>`) | Display name (`name:`) |
|---|---|
| `test-fast` | `Tier 3 · e2e — fast` |
| `test-explore` | `Tier 3 · e2e — explore` |

The manual-only `e2e-network-card80.yml` (single job `test-card80`,
display name `Tier 3 · e2e — card80 (manual dispatch)`) and the
`test-ignored-minimax.yml` workflow are also informational; they
show up as checks but do not block merges.

The `codeql` and `cargo-audit` workflows are also informational; they
show up as checks but do not block merges. `cargo-audit` runs on a PR
or a push only when `Cargo.toml`, `Cargo.lock`, `.cargo/audit.toml`
or the workflow itself changes. Neither runs on a schedule since the
Rust pipeline was archived (tag `rust-final`). A manual `cargo-audit`
dispatch with `track_issue` does not fail on an advisory: it keeps one
tracking issue (`cargo-audit: RustSec advisories on main`) up to date
and closes it on the first clean run (`scripts/cargo-audit-issue.sh`). Advisories
that do not apply are ignored, each with a reason, in
`.cargo/audit.toml`.

### Workflow concurrency policy (added 2026-09, closes #878)

**Invariant: no workflow in this repo cancels an in-flight run on a
new push or PR.** Every workflow uses `cancel-in-progress: false`.
Two patterns are sanctioned by
[`docs/adr/0011-no-cancel-in-progress.md`](adr/0011-no-cancel-in-progress.md):

- **Pattern A — `run_id`-keyed.** Cheap workflows (no upstream
  token cost, ≤ 10 min wall-clock): use
  `group: <workflow>-${{ github.run_id }}` + `cancel-in-progress: false`.
  Each dispatch becomes its own concurrency group; nothing cancels,
  nothing queues. Used by `ci.yml`, `cli-doc-sync.yml`,
  `events-doc-sync.yml`, `test-skips-doc-sync.yml`,
  `e2e-network.yml`, `e2e-network-card80.yml`.
- **Pattern B — ref-keyed + `queue: max`.** Expensive workflows
  (real upstream token spend, publish side-effects, per-job scanner
  load): use the same group key as today plus `queue: max`. The
  queue backpressures duplicate dispatches instead of cancelling
  them. Used by `test-ignored-minimax.yml` (#738), `release.yml`
  (#741), `post-release-validation.yml`, `cargo-audit.yml` (#742),
  `codeql.yml` (#742).

Why a push no longer cancels its predecessor: GitHub renders
cancelled runs as failed checks on the commit page, so a follow-up
push that fixes nothing visible would still leave the previous
commit marked red. The maintainer's policy — *"if I push, my last
commit's CI is what I get"* — rules out that class of audit-trail
pollution. The full rationale lives in
[ADR-0011](adr/0011-no-cancel-in-progress.md); the
enforcement is `scripts/check-no-cancel-in-progress.sh` (wired into
`make guard-deps` and `scripts/gauntlet.sh`).

### Post-release validation (added 2026-09, see issue #761; manual trigger added 2026-09, see issue #882)

`post-release-validation.yml` is a **manual-dispatchable** workflow
that fires when `release.yml` completes (any conclusion) **and** when
dispatched manually via `workflow_dispatch`. It runs the real-LLM
validation suite against the **immutable tag commit SHA** (via
`${{ github.event.workflow_run.head_sha }}` for the auto path, or
the operator-supplied `tag` / `commit_sha` input for the dispatch
path) and is informational, not required:

| Job ID | Display name |
|---|---|
| `validate-inputs` | `Validate · dispatch inputs` (dispatch path only; skipped on `workflow_run`) |
| `preflight-minimax` | `T3 · preflight — minimax (post-release)` |
| `test-ignored-minimax` | `T2 · cargo test -- --ignored (minimax, post-release)` |
| `e2e-network-on-tag` | `T3 · e2e-network on tag (post-release)` |
| `notify-on-failure` | `Surface failure for human/AI review` |

It exists to:

1. **Shift the per-push LLM cost to per-release.** A push to `main`
   fires `e2e-network.yml` + `test-ignored-minimax.yml` (each
   consumes ~$0.61 of MiniMax-M3 budget per run; ~1.3M tokens/week
   at the current push cadence). After R2 lands, only the release
   tag triggers the real-LLM suite — a ~85% cost reduction.
2. **Release-time truth.** The tag commit is what consumers install;
   validating against the tag SHA is more honest than validating
   against a moving branch tip.
3. **Failure visibility without merge-block.** The release
   publishes normally; `notify-on-failure` posts a `::warning::`
   annotation on the run page that names the failing tag and SHA,
   so a human / AI operator can triage quota vs flake vs real bug
   without the commit page flashing red on every push.
4. **Manual re-validation of any tag/commit (added by #882).** The
   `workflow_dispatch` arm lets an operator re-run the exact same
   suite against any reachable tag or commit, on demand, with no
   side effects — e.g. to confirm a flake fix without re-cutting
   the tag. Inputs are mutually exclusive (`tag` xor `commit_sha`),
   shape-validated (`^v[0-9]+\.[0-9]+\.[0-9]+$` or
   `^[0-9a-f]{40}$`), and tag-existence-checked against `origin`
   before any real-LLM budget is spent.

```bash
# Re-validate the current branch tip:
gh workflow run post-release-validation.yml --ref main
# Re-validate an existing tag commit:
gh workflow run post-release-validation.yml --ref main -f tag=v0.17.1
# Re-validate any reachable 40-char SHA:
gh workflow run post-release-validation.yml --ref main -f commit_sha=<40-hex>
```

The `protect-main` ruleset does **not** need a PUT. The
post-release-validation jobs surface as checks but do not block
merges (matching the existing `e2e-network` / `test-ignored-*`
informational semantics). The 8-context required-checks list is
unchanged.

### Merge order for the post-release migration

The migration requires two PRs (cannot be one because the
`workflow_run` trigger has a default-branch rule — the new workflow
file must exist on `main` before the first dispatch):

1. **PR #1 (this PR):** add `.github/workflows/post-release-validation.yml`
   to `main`. No other workflow changes. The first release after
   this merge triggers the new workflow for the first time.
2. **PR #2 (follow-up):** remove the `push: branches: [main]` block
   from `.github/workflows/e2e-network.yml` and
   `.github/workflows/test-ignored-minimax.yml`. Both retain their
   `workflow_dispatch:` arm for manual re-runs. From this point,
   the real-LLM suite only runs on releases (and on manual
   dispatch).

Between PR #1 and PR #2, both the old (push) and new (workflow_run)
paths fire on every release. Acceptable; one release cycle (~1 week).

## Apply it — copy-paste block

Run these once from the repo root. They require `admin` permission on the
repo (you have it).

The rulesets API is **PUT-the-whole-ruleset**: you can't PATCH just one rule.
So we GET the current rules, append the new one, then PUT the whole thing.
This guarantees we don't lose any of the existing rules.

```bash
# 1. Confirm admin permission
gh api /repos/airvzxf/moagan --jq .permissions

# 2. GET current ruleset
gh api /repos/airvzxf/moagan/rulesets/19743104 > /tmp/ruleset.json

# 3. Build the new ruleset JSON: existing rules + new required_status_checks
#
# IMPORTANT: the `context` strings below MUST match the GitHub-reported
# check name exactly, which is the `name:` field of each job in
# .github/workflows/ci.yml (NOT the `jobs.<id>` key). Currently:
#   T0 · fmt-check
#   T0 · guard-deps
#   T1 · clippy
#   T2 · cargo test --lib --bins
#   T2 · cargo test --tests (integration)
#   T2 · cargo test --doc
#   T3 · make smoke
#   T3 · make e2e (local mock pipeline)
# Renaming any of these requires updating this ruleset too, otherwise
# the merge will be blocked with "8 of 8 required status checks are
# expected" (the contexts are tracked by display name).
jq '.rules += [{
  "type": "required_status_checks",
  "parameters": {
    "strict_required_status_checks_policy": true,
    "required_status_checks": [
      { "context": "T0 · fmt-check" },
      { "context": "T0 · guard-deps" },
      { "context": "T1 · clippy" },
      { "context": "T2 · cargo test --lib --bins" },
      { "context": "T2 · cargo test --tests (integration)" },
      { "context": "T2 · cargo test --doc" },
      { "context": "T3 · make smoke" },
      { "context": "T3 · make e2e (local mock pipeline)" }
    ]
  }
}]' /tmp/ruleset.json > /tmp/ruleset-new.json

# 4. PUT the updated ruleset
gh api \
  --method PUT \
  -H "Accept: application/vnd.github+json" \
  /repos/airvzxf/moagan/rulesets/19743104 \
  --input /tmp/ruleset-new.json

# 5. Verify
gh api /repos/airvzxf/moagan/rulesets/19743104 \
  --jq '{name, target, enforcement, rules: [.rules[] | .type]}'
```

Expected output after step 5:

```json
{
  "name": "protect-main",
  "target": "branch",
  "enforcement": "active",
  "rules": [
    "deletion",
    "non_fast_forward",
    "pull_request",
    "required_linear_history",
    "required_status_checks",
    "required_signatures"
  ]
}
```

Then check the contexts:

```bash
gh api /repos/airvzxf/moagan/rulesets/19743104 \
  --jq '.rules[] | select(.type == "required_status_checks") | .parameters'
```

Should print:

```json
{
  "strict_required_status_checks_policy": true,
  "required_status_checks": [
    { "context": "T0 · fmt-check" },
    { "context": "T0 · guard-deps" },
    { "context": "T1 · clippy" },
    { "context": "T2 · cargo test --lib --bins" },
    { "context": "T2 · cargo test --tests (integration)" },
    { "context": "T2 · cargo test --doc" },
    { "context": "T3 · make smoke" },
    { "context": "T3 · make e2e (local mock pipeline)" }
  ]
}
```

## When to update

Re-run the GET-modify-PUT cycle whenever:

- A new required status check is added to `.github/workflows/ci.yml` (add it
  to `required_status_checks[].context`).
- A CI job is renamed (the `context` array must match the new display name —
  they are case-sensitive and are the `name:` field of the job, not the
  `jobs.<id>` key; see [Job IDs vs display names](#job-ids-vs-display-names)).
- You move from solo to team (set `required_approving_review_count > 0` on
  the `pull_request` rule; `require_code_owner_review` is already `true`
  on the ruleset, see line 42 above).
- `.github/CODEOWNERS` is added or its paths change — the ruleset
  `pull_request` rule must be re-PUT to toggle
  `require_code_owner_review` accordingly (see [Optional hardening](#optional-hardeningskip-already-applied--kept-here-for-reference) below).

## Repo-level Actions hardening (applied)

These live on the repo settings, not on the ruleset:

```bash
# 1. SHA-pinning required — every action referenced from a workflow
#    must be pinned to a commit SHA. The legacy tag-style references
#    (e.g. actions/checkout@v4) were already replaced by the
#    ci(workflow) commit in the same dependency-hardening PR.
gh api -X PUT /repos/airvzxf/moagan/actions/permissions \
  -H "Accept: application/vnd.github+json" \
  -H "Content-Type: application/json" \
  --input '{"enabled": true, "allowed_actions": "all", "sha_pinning_required": true}'

# 2. Default workflow token is read-only. A workflow that needs
#    write access must declare it explicitly in the workflow's
#    `permissions:` block.
gh api -X PUT /repos/airvzxf/moagan/actions/permissions/workflow \
  -H "Accept: application/vnd.github+json" \
  -H "Content-Type: application/json" \
  --input '{"default_workflow_permissions": "read", "can_approve_pull_request_reviews": false}'

# 3. Use the PR title as the squash-commit subject and the PR body as
#    the commit body. Combined with `Closes #N` in the template, this
#    preserves the issue link in the squash commit.
gh api -X PATCH /repos/airvzxf/moagan \
  -H "Accept: application/vnd.github+json" \
  -H "Content-Type: application/json" \
  --input '{
    "use_squash_pr_title_as_default": true,
    "squash_merge_commit_title": "PR_TITLE",
    "squash_merge_commit_message": "PR_BODY",
    "delete_branch_on_merge": true,
    "web_commit_signoff_required": true
  }'
```

After these land, the GitHub UI will:

- Reject any workflow whose `uses:` references a tag rather than a SHA.
- Reject any workflow that requests a write scope without declaring it
  in a `permissions:` block.
- Use the PR title as the commit title on every squash merge.
- Delete the source branch automatically after merge.
- Require a web-editor sign-off for commits made via the GitHub web UI.



## Optional hardening (skip / already applied — kept here for reference)

### `required_signatures` — applied

```bash
# 1. GET
gh api /repos/airvzxf/moagan/rulesets/19743104 > /tmp/ruleset.json

# 2. Add required_signatures if missing
jq '
  .rules |= (
    if (map(.type) | index("required_signatures")) then . else . + [{
      "type": "required_signatures"
    }] end
  )
' /tmp/ruleset.json > /tmp/ruleset-new.json

# 3. PUT (after stripping read-only fields: id, node_id, created_at,
#    updated_at, _links, source_type, source, current_user_can_bypass)
gh api \
  --method PUT \
  -H "Accept: application/vnd.github+json" \
  /repos/airvzxf/moagan/rulesets/19743104 \
  --input /tmp/ruleset-new.json
```

### `require_code_owner_review` — applied

```bash
# 1. GET
gh api /repos/airvzxf/moagan/rulesets/19743104 > /tmp/ruleset.json

# 2. Flip require_code_owner_review on the pull_request rule
jq '
  .rules |= (
    map(
      if .type == "pull_request" then
        .parameters.require_code_owner_review = true
      else . end
    )
  )
' /tmp/ruleset.json > /tmp/ruleset-new.json

# 3. PUT (same read-only field strip as above)
```

### `required_approving_review_count > 0` — NOT applied

Flip this when co-maintainers are added. With the current single-owner
setup it would block every PR until the owner self-approves, which is
the same as the current behaviour with `require_code_owner_review: true`
minus the dry-run.

## Status badge

The README badge is wired against `ci.yml`:

```markdown
[![ci](https://github.com/airvzxf/moagan/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/ci.yml)
```

The badge reflects the workflow file, not individual jobs. The ruleset
`required_status_checks` rule depends on the job IDs — keep them in sync.