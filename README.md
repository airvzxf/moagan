# Moagan

[![ci](https://github.com/airvzxf/moagan/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/ci.yml)
[![release](https://github.com/airvzxf/moagan/actions/workflows/release.yml/badge.svg)](https://github.com/airvzxf/moagan/actions/workflows/release.yml)
[![codeql](https://github.com/airvzxf/moagan/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/codeql.yml)
[![cargo-audit](https://github.com/airvzxf/moagan/actions/workflows/cargo-audit.yml/badge.svg?branch=main)](https://github.com/airvzxf/moagan/actions/workflows/cargo-audit.yml)
[![AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](https://github.com/airvzxf/moagan/blob/main/LICENSE)

> **Archived (2026-12-07).** The Rust pipeline described below is frozen
> at tag [`rust-final`](https://github.com/airvzxf/moagan/tree/rust-final)
> and no longer maintained; its open issues and dependency PRs were
> closed. Moagan is being rebuilt around a smaller idea: frontier models
> from different vendors each write a full proposal, their decisions are
> compared (consensus, unique ideas, conflicts, gaps), and the owner
> adopts or rejects them in a decision ledger that feeds the next round.
> The new prototype will live in this repository.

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
