"""Tests for council.py with a fake model backend: python3 -m unittest test_council."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import council

SYNTH_OK = """Merged.

```json
{"ledger": [
  {"id": "D1", "area": "data", "decision": "SQLite", "status": "adopted", "kind": "consensus",
   "reason": "one file", "cost_if_wrong": "migration", "cheapest_test": "load 10k rows"},
  {"id": "D2", "decision": "Who shares an inventory?", "status": "pending", "kind": "gap"}
 ],
 "questions": ["q1", "q2", "q3"],
 "digest": "Round digest."}
```
"""


class FakeModels:
    def __init__(self, synth_answers, fail=()):
        self.synth_answers = list(synth_answers)
        self.fail = set(fail)
        self.prompts = []

    def __call__(self, model, prompt, effort, log, role):
        self.prompts.append((role, model, prompt))
        if role.startswith("synth"):
            return self.synth_answers.pop(0)
        if model in self.fail:
            raise council.CouncilError(f"{model} down")
        return f"## Proposal\nfrom {model}\n## Decisions\n- [decide] x\n## Questions for the owner\n1. y?"


class RoundTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name)
        (self.work / "idea.md").write_text("Una app para {encontrar} cosas.", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_round(self, fake, members=("m-a", "m-b", "m-c"), max_questions=2):
        with mock.patch.object(council, "call_model", fake):
            return council.run_round(self.work, list(members), "synth-model", "low", max_questions, seed=1)

    def test_council_round_writes_ledger_questions_and_hides_members(self):
        fake = FakeModels([SYNTH_OK])
        rdir = self.run_round(fake)
        ledger = json.loads((self.work / "ledger.json").read_text())
        self.assertEqual([e["id"] for e in ledger], ["D1", "D2"])
        self.assertEqual(ledger[0]["round"], 1)
        self.assertEqual((rdir / "questions.md").read_text(), "1. q1\n2. q2\n")
        self.assertIn("**D1** [data] SQLite", (self.work / "ledger.md").read_text())
        synth_prompt = fake.prompts[-1][2]
        self.assertIn("## P3", synth_prompt)
        for model in ("m-a", "m-b", "m-c"):
            self.assertNotIn(model, synth_prompt.replace(f"from {model}", ""))
        self.assertEqual(sorted(json.loads((rdir / "labels.json").read_text())),
                         ["P1", "P2", "P3"])

    def test_braces_in_owner_text_survive_formatting(self):
        fake = FakeModels([SYNTH_OK])
        self.run_round(fake)
        self.assertIn("Una app para {encontrar} cosas.", fake.prompts[0][2])

    def test_failed_member_is_skipped(self):
        fake = FakeModels([SYNTH_OK], fail={"m-b"})
        rdir = self.run_round(fake)
        self.assertEqual(len(list(rdir.glob("proposal-*"))), 2)
        self.assertIn("2 independent", fake.prompts[-1][2])

    def test_invalid_synth_is_retried_once_then_fails_without_touching_ledger(self):
        fake = FakeModels(["no json", SYNTH_OK])
        self.run_round(fake)
        self.assertTrue((self.work / "ledger.json").exists())

        (self.work / "ledger.json").write_text("[]")
        fake = FakeModels(["no json", "still none"])
        with self.assertRaises(council.CouncilError):
            self.run_round(fake)
        self.assertEqual((self.work / "ledger.json").read_text(), "[]")

    def test_dropped_ids_are_kept_and_rounds_count_only_completed_ones(self):
        self.run_round(FakeModels([SYNTH_OK]))
        with self.assertRaises(council.CouncilError):
            self.run_round(FakeModels(["bad", "bad"]))
        only_d1 = SYNTH_OK.replace(
            ',\n  {"id": "D2", "decision": "Who shares an inventory?", "status": "pending", "kind": "gap"}', "")
        rdir = self.run_round(FakeModels([only_d1]))
        self.assertEqual(rdir.name, "round-2")
        ledger = json.loads((self.work / "ledger.json").read_text())
        self.assertEqual([e["id"] for e in ledger], ["D1", "D2"])
        self.assertIn("dropped", ledger[1]["note"])
        self.assertEqual(ledger[0]["round"], 1)

    def test_validate_rejects_bad_status_and_duplicate_ids(self):
        with self.assertRaises(ValueError):
            council.validate({"ledger": [{"id": "D1", "decision": "x", "status": "maybe"}]})
        with self.assertRaises(ValueError):
            council.validate({"ledger": [{"id": "D1", "decision": "x", "status": "adopted"},
                                         {"id": "D1", "decision": "y", "status": "adopted"}]})


if __name__ == "__main__":
    unittest.main()
