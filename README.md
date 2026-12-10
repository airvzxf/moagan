# Moagan

> **Closed on 2026-12-10. Moagan is not viable and is no longer
> developed; this repository is archived (read-only).** Experiments
> whose pass and fail criteria were written down before they ran showed
> that neither form of Moagan gives a gain large enough to be worth its
> time and cost. The results and the reasons are below.

## Why Moagan was closed

Moagan set out to answer technical design questions better than a
single frontier model can. It took two forms, one after the other. Both
were tested on the same real project, an inventory app, and neither
passed.

### 1. Mass sampling, curation and ranking (the Rust pipeline): lost

The pipeline generated 90,529 candidate theses with a cheap model
(MiniMax M3), grouped them into 8,784 ideas over 27 decision areas, and
composed a solution from that library. In a blind test (October to
December 2026), three solutions composed from the library competed area
by area with four direct answers from frontier models (Claude Opus 5.5
and Gemini 4, each once plain and once deliberate).

- To win, the composed solutions had to take at least 18 of the 27
  areas. They took **3**. The direct Gemini answers took 21 and the
  direct Claude answers took 2.
- The same Claude model scored the same with and without the library
  (1 area each): the library added nothing.
- Two blind LLM judges (Claude Sonnet and Gemini) came to the same
  3 of 27.

Volume from one cheap model did not help. What helped was a second
frontier model from another vendor.

### 2. A council of frontier models from different vendors: too little for too much

The rebuilt idea: three to five frontier models from different vendors
each write a full proposal, their decisions are compared (consensus,
unique ideas, conflicts, gaps), and the owner adopts or rejects each
one in a decision ledger that feeds the next round. It was tested by
replaying the project from its one-line idea and counting how many of
the 49 decisions the project really made each approach reached, with
two runs per approach, scored by judges from model families that took
no part in the runs.

- The council reached **28 of 49** decisions. Opus alone in a plain
  chat reached 18.5: a 1.5× gain. Opus with the same ledger process
  reached 24, and so did four Opus copies run as a council; mixing
  vendors added 4 decisions over that (1.17×).
- A full council run took **74–76 minutes**, against 10–11 for Opus in
  a chat. A single round took 10 to 22 minutes.
- It produced 15,000–17,000 words to read, about **5 times** the chat.
- It cost about **12 USD** of Claude usage (at API list prices) plus
  4 USD of OpenRouter per run, against about 3 USD for Opus in a chat.

The council did not fail this experiment: it covered more decisions
than any other approach. It was closed because the gain is moderate
and its price does not fit daily use.

### 3. The bar it had to meet

To be worth using, Moagan had to make a clear, noticeable difference
and fit into a normal working session: be called at the start of a
project or at each decision, answer in under 10 minutes, keep the
session's context small, cost little per query, and need no
pay-per-call API spending on top of existing subscriptions. A 1.5× gain
that takes 75 minutes and five times the reading does not meet that
bar. Using it at each decision was never even tested, because one round
already takes longer than 10 minutes.

## What remains

The one lesson that held in every experiment: a second frontier model
from another vendor finds things the first one misses. That needs no
product. Asking such a model for a short second opinion on a plan or a
decision (about ten lines, in under a minute) keeps most of the value.

This repository keeps, for reference only:

- the Rust pipeline, frozen at tag
  [`rust-final`](https://github.com/airvzxf/moagan/tree/rust-final);
  everything after this section describes it;
- the council prototype used in the experiments, in
  [`.claude/skills/council/`](.claude/skills/council/).

---

*Everything below documents the archived Rust pipeline. It is kept for
reference and is no longer maintained.*

[![ci](https://github.com/airvzxf/moagan/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/ci.yml)
[![release](https://github.com/airvzxf/moagan/actions/workflows/release.yml/badge.svg)](https://github.com/airvzxf/moagan/actions/workflows/release.yml)
[![codeql](https://github.com/airvzxf/moagan/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/codeql.yml)
[![cargo-audit](https://github.com/airvzxf/moagan/actions/workflows/cargo-audit.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/cargo-audit.yml)
[![AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](https://github.com/airvzxf/moagan/blob/main/LICENSE)

> Multi-agent system for technical problems through massive solution exploration, curation, and ranking.

Moagan is a Rust binary that orchestrates multiple LLM providers to explore, validate, critique, repair, judge, and rank competing technical proposals. It enforces hard constraints, preserves real dissent, and only lets synthesis replace its sources when the synthesis proves itself.

## Modes

| Mode | Cardinality | Purpose |
|---|---|---|
| `fast` | ~6 calls | Quick top-3 candidates. |
| `standard` | ~20 calls | Balanced proposals + critics + judges. |
| `deep` | (v0.2+) | DAG decomposition + specialised execution. |
| `explore` | (v0.2+) | Wide fan-out, no synthesis. |
| `batch` | (v0.2+) | Deterministic, non-interactive. |
| `discover` (subcommand) | cells × theses × temperatures, + 1 curator call per cell | Curated catalogue of theses per decision, no winner. See [Discover](#discover). |

## Quickstart

```bash
# Build
cargo build --release

# Smoke (mock provider, no API key)
./target/release/moagan run --mode fast \
    --prompt "List the seven colors of the rainbow in order" \
    --provider mock:mock-model

# Live run (requires MINIMAX_API_KEY)
export MINIMAX_API_KEY=sk-cp-...
./target/release/moagan run --mode fast \
    --prompt "List the seven colors of the rainbow in order" \
    --provider minimax:MiniMax-M3
```

At startup, Moagan best-effort loads the first `.env` found from the current working directory upward. Existing environment variables are never overwritten, so values explicitly set in the shell take precedence over `.env`. A successful load reports the file path on stderr; set `MOAGAN_QUIET=1` to suppress that notice without disabling loading. A missing `.env` is silently ignored.

### Auto-detected `max_tokens`

Moagan probes each `(provider, model)` once at first startup to
discover the real `max_tokens` ceiling. The discovered values are
persisted at `~/.local/share/moagan/max_tokens_auto.toml` and
verified again once the row is older than a day. Disable with
`MOAGAN_MAX_TOKEN_AUTO=0` or set `max_token_auto = None` in
`~/.config/moagan/config.toml`. See
[`src/llm/probe_table.rs`](src/llm/probe_table.rs) (table + sidecar
schema) and [`src/llm/max_tokens.rs`](src/llm/max_tokens.rs)
(env-var resolution chain) for the full algorithm and tuning knobs.

### Probe freshness

The four auto-probes (`max_tokens`, temperatures, `top_p`, `top_k`)
skip a `(provider, model)` whose sidecar row was verified less than
`MOAGAN_PROBE_TTL_SECS` seconds ago (default `86400`, one day): a
second invocation within that window makes no probe request. Set
`MOAGAN_PROBE_TTL_SECS=0` to verify on every invocation, or run
`moagan probe <kind>` to probe on demand. See
[`src/llm/probe_ttl.rs`](src/llm/probe_ttl.rs).

### Auto-detected `temperatures`

Since v0.9.11, Moagan also auto-detects the supported
sampling-temperature set per `(provider, model)` and persists it at
`~/.local/share/moagan/temperatures_auto.toml`. The probe runs once
per fresh model on first startup in the background; the runtime
rewrites out-of-range requests to the nearest valid value via
`TemperatureTable::nearest_supported(...)` and emits a
`tracing::warn!` so the operator can see when a clamp fires. The
operator-driven counterpart is
`moagan probe temperature --provider PROVIDER:MODEL [--persist-union]
[--batch-size N] [--dry-run]`. See
[`src/llm/temperature_probe.rs`](src/llm/temperature_probe.rs) for
the algorithm, the sidecar format, and the `--persist-union` operator
cap.

## Discover

`moagan discover` explores a problem instead of ranking proposals. You
list the decisions to explore as a matrix (`--matrix-spec
'dimension=facet,facet;…'`); each cell gets independent theses at the
temperatures you choose; one curator call per cell groups them (★
representative, folded duplicates, tensions); and
`<run>/final/` holds a catalogue that lists every thesis exactly once:
`README.md`, one `<dimension>/<facet>.md` per cell,
`constraints-annex.md` and `catalog.json`.

```bash
# Count the calls first (no model call)
./target/release/moagan discover --prompt "$(cat PROMPT.md)" \
    --provider minimax:MiniMax-M3 --matrix-spec 'auth=oauth,api-key;storage=sql,kv' \
    --theses-per-cell 2 --explain

# Run it; `moagan continue --kind discovery --run-id <id>` resumes or retries
./target/release/moagan discover --non-interactive --prompt "$(cat PROMPT.md)" \
    --provider minimax:MiniMax-M3 --matrix-spec 'auth=oauth,api-key;storage=sql,kv' \
    --theses-per-cell 2 \
    --temperature-profile "provider=minimax:MiniMax-M3;temperatures=0.7,1.0;replicas=1"
```

How to write the prompt and the matrix, and how to read the catalogue:
[`docs/discover-guide.md`](docs/discover-guide.md). Design:
[ADR-0013](docs/adr/0013-discover-catalogue-pipeline.md).

## Architecture

The canonical architecture spec is the source itself:
[`src/lib.rs`](src/lib.rs) declares every module, and the
rustdoc on each module describes its persistence model and
provider/prompt contracts. (The pre-existing
`docs/ARCHITECTURE.md` link in this section was a stale reference;
the file does not exist. See issue #801. A future cluster will
extract the rustdoc into a published `docs/architecture.md` per
EPIC #674.)

## License

GNU Affero General Public License v3.0 or later. See [`LICENSE`](LICENSE).

Copyright (C) 2026 Israel Alberto Roldan Vega.
