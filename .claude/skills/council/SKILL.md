---
name: council
description: Turn a one-line product idea into a decision ledger, round by round, with one model (the process) or a council of frontier models from different vendors. Use when the owner wants inception or grooming of an idea (product, business, architecture, software, hardware, services, data flows) rather than code.
---

# Council

A prototype of the new moagan core. It tests one claim: a decision ledger
built round by round, by one model or by a council of frontier models from
different vendors, finds more of the decisions a product needs than free chat
with a single model. Until an experiment says so, treat it as a tool for that
experiment, not as a product.

## Roles

- **The models** propose. Each member writes a full proposal on its own,
  without seeing the others.
- **The synthesizer** keeps the ledger: it splits the proposals into atomic
  decisions, classifies them (consensus, unique, clash, gap; `single` with
  one member), makes the scope and risk calls, and runs a friction and
  subtraction pass.
- **The owner** answers only what the models cannot know: how they and their
  users live and work, where it runs, and contradictions between their own
  statements. Never ask the owner to rank importance or decide scope.

## One round

A work folder holds:

| File | Who writes it | What |
|---|---|---|
| `idea.md` | the owner | the idea, in their words |
| `answers.md` | the owner | answers to the questions of earlier rounds |
| `ledger.json`, `ledger.md` | the script | every decision with status, kind, reason, cost if wrong, cheapest test |
| `round-N/` | the script | the proposals, `labels.json` (which file is P1..Pn), the raw synthesis, `digest.md`, `questions.md` |
| `calls.jsonl` | the script | one line per model call: seconds, tokens, cost |

```bash
# Single-model process (one member)
python3 .claude/skills/council/council.py round <work>

# Council: members from different vendors
python3 .claude/skills/council/council.py round <work> \
  --members claude-opus-5-5,google/gemini-4-argon,openai/gpt-6.2-astra,qwen/qwen4-max
```

Ids starting with `claude-` run through `claude -p` with no tools, in an empty
temporary folder. Every other id goes to OpenRouter; the key comes from
`OPENROUTER_API_KEY` or `~/.config/moagan/keys/openrouter`. The synthesizer
sees the proposals as P1..Pn in random order (`--seed` fixes it). A failed
member is skipped; a synthesizer answer that is not valid JSON is retried once,
and a second failure leaves the ledger untouched.

After each round, show the owner `round-N/digest.md` and
`round-N/questions.md`, write their answers into `answers.md`, and run the
next round. Stop when the ledger has no clash and no gap left, or when testing
the open hypotheses costs less than another round of discussion.

## Tests

```bash
cd .claude/skills/council && python3 -m unittest test_council
```

The tests replace the model calls with a fake; they never reach a provider.
