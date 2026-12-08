#!/usr/bin/env python3
"""Council prototype: one round of independent proposals plus a decision ledger.

A round reads `idea.md`, `answers.md` and `ledger.json` from a work folder,
asks every member model for a full proposal, lets a synthesizer merge them into
the ledger, and writes the questions only the owner can answer. With one member
it is the single-model process; with several it is the council.

Models whose id starts with `claude-` run through `claude -p` with no tools;
every other id goes to OpenRouter. Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent / "prompts"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_KEY_FILE = Path.home() / ".config/moagan/keys/openrouter"
STATUSES = {"adopted", "rejected", "pending", "hypothesis"}
KINDS = {"consensus", "unique", "clash", "gap", "single"}
REQUIRED = ("id", "decision", "status")
TIMEOUT_S = 2400


class CouncilError(Exception):
    """A round could not finish; the ledger is left untouched."""


def read(path: Path, default: str = "") -> str:
    return path.read_text(encoding="utf-8") if path.exists() else default


def call_model(model: str, prompt: str, effort: str, log: Path, role: str) -> str:
    """Call one model and append one line to the call log. Raises CouncilError."""
    t0 = time.monotonic()
    entry: dict = {"role": role, "model": model, "effort": effort}
    try:
        if model.startswith("claude-"):
            text, usage = _call_claude(model, prompt, effort)
        else:
            text, usage, effort = _call_openrouter(model, prompt, effort)
            entry["effort"] = effort
        entry.update(usage, ok=True)
        return text
    except CouncilError as err:
        entry.update(ok=False, error=str(err)[:500])
        raise
    finally:
        entry["seconds"] = round(time.monotonic() - t0)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _call_claude(model: str, prompt: str, effort: str) -> tuple[str, dict]:
    with tempfile.TemporaryDirectory(prefix="council-") as neutral:
        cmd = ["claude", "-p", "--model", model, "--effort", effort, "--tools", "",
               "--output-format", "json", "--no-session-persistence"]
        try:
            run = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                                 cwd=neutral, timeout=TIMEOUT_S, check=False)
        except (OSError, subprocess.TimeoutExpired) as err:
            raise CouncilError(f"{model}: {err}") from err
    try:
        out = json.loads(run.stdout)
    except json.JSONDecodeError as err:
        raise CouncilError(f"{model}: rc={run.returncode} {run.stderr[-300:]}") from err
    if out.get("is_error") or not out.get("result"):
        raise CouncilError(f"{model}: {str(out.get('result'))[:300]}")
    usage = out.get("usage") or {}
    return out["result"], {"in": usage.get("input_tokens"), "out": usage.get("output_tokens"),
                           "usd": out.get("total_cost_usd")}


def _call_openrouter(model: str, prompt: str, effort: str) -> tuple[str, dict, str]:
    key = os.environ.get("OPENROUTER_API_KEY") or read(DEFAULT_KEY_FILE).strip()
    if not key:
        raise CouncilError("no OpenRouter key: set OPENROUTER_API_KEY or write " + str(DEFAULT_KEY_FILE))
    for attempt_effort in dict.fromkeys([effort, "high"]):
        body = {"model": model, "max_tokens": 48000, "usage": {"include": True},
                "reasoning": {"effort": attempt_effort},
                "messages": [{"role": "user", "content": prompt}]}
        req = urllib.request.Request(OPENROUTER_URL, data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                out = json.load(resp)
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")[:300]
            if err.code == 400 and "effort" in detail.lower() and attempt_effort != "high":
                continue
            raise CouncilError(f"{model}: HTTP {err.code} {detail}") from err
        except (OSError, json.JSONDecodeError) as err:
            raise CouncilError(f"{model}: {err}") from err
        choice = (out.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content")
        if not text:
            raise CouncilError(f"{model}: empty answer {json.dumps(out.get('error'))[:300]}")
        usage = out.get("usage") or {}
        return text, {"in": usage.get("prompt_tokens"), "out": usage.get("completion_tokens"),
                      "usd": usage.get("cost"), "finish": choice.get("finish_reason")}, attempt_effort
    raise CouncilError(f"{model}: effort rejected")


def extract_json(text: str) -> dict:
    """Return the last ```json fenced object in text."""
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if not blocks:
        raise ValueError("no ```json block")
    data = json.loads(blocks[-1])
    if not isinstance(data, dict):
        raise ValueError("the JSON block is not an object")
    return data


def validate(data: dict) -> tuple[list[dict], list[str], str]:
    ledger = data.get("ledger")
    if not isinstance(ledger, list) or not ledger:
        raise ValueError("`ledger` must be a non-empty list")
    ids = [e.get("id") for e in ledger if isinstance(e, dict)]
    if len(ids) != len(ledger) or len(set(ids)) != len(ids):
        raise ValueError("ledger entries must be objects with unique ids")
    for entry in ledger:
        missing = [k for k in REQUIRED if not entry.get(k)]
        if missing:
            raise ValueError(f"ledger entry {entry.get('id')!r} lacks {missing}")
        if entry["status"] not in STATUSES:
            raise ValueError(f"ledger entry {entry['id']!r} has status {entry['status']!r}")
        if entry.get("kind") and entry["kind"] not in KINDS:
            raise ValueError(f"ledger entry {entry['id']!r} has kind {entry['kind']!r}")
    questions = data.get("questions") or []
    if not isinstance(questions, list) or not all(isinstance(q, str) for q in questions):
        raise ValueError("`questions` must be a list of strings")
    return ledger, questions, str(data.get("digest") or "")


def merge(old: list[dict], new: list[dict], round_no: int) -> list[dict]:
    """New ledger, plus every old entry the synthesizer dropped (ids are never lost)."""
    seen = {e["id"] for e in new}
    first_round = {e["id"]: e.get("round") for e in old}
    for entry in new:
        entry.setdefault("round", first_round.get(entry["id"]) or round_no)
    kept = [dict(e, note="kept: the synthesizer dropped it") for e in old if e["id"] not in seen]
    return new + kept


def ledger_md(ledger: list[dict]) -> str:
    if not ledger:
        return "(empty)"
    order = ["adopted", "hypothesis", "pending", "rejected"]
    lines = []
    for status in order:
        rows = [e for e in ledger if e["status"] == status]
        if not rows:
            continue
        lines.append(f"## {status} ({len(rows)})\n")
        for e in rows:
            extra = " · ".join(x for x in (e.get("reason"), e.get("cost_if_wrong") and f"if wrong: {e['cost_if_wrong']}",
                                           e.get("cheapest_test") and f"test: {e['cheapest_test']}") if x)
            area = f"[{e['area']}] " if e.get("area") else ""
            lines.append(f"- **{e['id']}** {area}{e['decision']}" + (f" — {extra}" if extra else ""))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def run_round(work: Path, members: list[str], synth: str, effort: str,
              max_questions: int, seed: int | None) -> Path:
    idea = read(work / "idea.md").strip()
    if not idea:
        raise CouncilError(f"{work / 'idea.md'} is missing or empty")
    answers = read(work / "answers.md").strip() or "(none yet)"
    ledger_path = work / "ledger.json"
    old = json.loads(read(ledger_path, "[]"))
    round_no = len([p for p in work.glob("round-*") if (p / "digest.md").exists()]) + 1
    rdir = work / f"round-{round_no}"
    if rdir.exists():  # an earlier attempt failed: keep it as evidence
        rdir.rename(work / f"round-{round_no}.failed-{int(time.time())}")
    rdir.mkdir()
    log = work / "calls.jsonl"
    ctx = {"idea": idea, "answers": answers, "ledger": ledger_md(old), "max_questions": max_questions}

    member_prompt = (PROMPTS / "member.md").read_text(encoding="utf-8").format(**ctx)
    proposals: list[tuple[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(members)) as pool:
        futures = {pool.submit(call_model, m, member_prompt, effort, log, f"member-{i}"): (i, m)
                   for i, m in enumerate(members, 1)}
        for fut in concurrent.futures.as_completed(futures):
            i, m = futures[fut]
            name = f"proposal-{i}-{re.sub(r'[^A-Za-z0-9.-]', '_', m)}.md"
            try:
                text = fut.result()
            except CouncilError as err:
                print(f"member {m} failed: {err}", file=sys.stderr)
                continue
            (rdir / name).write_text(text, encoding="utf-8")
            proposals.append((name, text))
    if not proposals:
        raise CouncilError("every member failed")

    rng = random.Random(seed)
    rng.shuffle(proposals)
    labels = {f"P{k}": name for k, (name, _) in enumerate(proposals, 1)}
    (rdir / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    blocks = "\n\n".join(f"## P{k}\n\n{text}" for k, (_, text) in enumerate(proposals, 1))
    synth_prompt = (PROMPTS / "synth.md").read_text(encoding="utf-8").format(
        n=len(proposals), proposals=blocks, **ctx)

    raw = call_model(synth, synth_prompt, effort, log, "synth")
    (rdir / "synth.md").write_text(raw, encoding="utf-8")
    try:
        ledger, questions, digest = validate(extract_json(raw))
    except (ValueError, json.JSONDecodeError) as err:
        retry = synth_prompt + f"\n\n# Your previous answer was invalid\n\n{err}. Answer again with valid JSON."
        raw = call_model(synth, retry, effort, log, "synth-retry")
        (rdir / "synth-retry.md").write_text(raw, encoding="utf-8")
        try:
            ledger, questions, digest = validate(extract_json(raw))
        except (ValueError, json.JSONDecodeError) as err2:
            raise CouncilError(f"synthesizer output invalid twice: {err2}") from err2

    merged = merge(old, ledger, round_no)
    questions = questions[:max_questions]
    ledger_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "ledger.md").write_text(ledger_md(merged), encoding="utf-8")
    (rdir / "digest.md").write_text(digest.strip() + "\n", encoding="utf-8")
    qtext = "".join(f"{k}. {q}\n" for k, q in enumerate(questions, 1))
    (rdir / "questions.md").write_text(qtext, encoding="utf-8")
    return rdir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("round", help="run one round in a work folder")
    rp.add_argument("work", type=Path)
    rp.add_argument("--members", default="claude-opus-5-5",
                    help="comma-separated model ids; one id = single-model process (default %(default)s)")
    rp.add_argument("--synth", default="claude-opus-5-5")
    rp.add_argument("--effort", default="xhigh")
    rp.add_argument("--max-questions", type=int, default=8)
    rp.add_argument("--seed", type=int, default=None, help="seed for the proposal order")
    sp = sub.add_parser("render", help="rewrite ledger.md from ledger.json")
    sp.add_argument("work", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "render":
            ledger = json.loads(read(args.work / "ledger.json", "[]"))
            (args.work / "ledger.md").write_text(ledger_md(ledger), encoding="utf-8")
            return 0
        members = [m.strip() for m in args.members.split(",") if m.strip()]
        rdir = run_round(args.work, members, args.synth, args.effort, args.max_questions, args.seed)
    except (CouncilError, OSError, json.JSONDecodeError) as err:
        print(f"council: {err}", file=sys.stderr)
        return 1
    print(rdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
