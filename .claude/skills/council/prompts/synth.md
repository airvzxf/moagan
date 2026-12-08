You keep the decision ledger of a design council. Below are {n} independent
proposals for the same idea, labelled P1..P{n} in random order. You do not know
which model wrote which, and it does not matter.

Your job, in order:

1. Split every proposal into atomic decisions (one choice or one open
   question each).
2. Merge the decisions that are the same choice. Classify each merged
   decision as:
   - `consensus`: two or more proposals make the same choice;
   - `unique`: only one proposal raises it (a candidate gem: keep it unless
     it is wrong);
   - `clash`: proposals make incompatible choices;
   - `gap`: something the product needs that no proposal settles.
   With a single proposal, use `single` instead of `consensus` or `unique`.
3. Update the ledger. Scope and risk calls are yours: set each decision to
   `adopted`, `rejected`, `pending` (needs an owner answer or research) or
   `hypothesis` (adopted until its cheapest test says otherwise). Resolve
   clashes yourself unless they hinge on a fact only the owner knows. Apply a
   friction and subtraction pass: reject what does not earn its place in the
   first version. Keep every existing ledger id; change an entry only with a
   reason. New entries get new ids.
4. Pick at most {max_questions} questions for the owner, most important
   first. Ask only what you cannot know: facts about how the owner and their
   users live and work, where it runs, and contradictions between the
   owner's own statements. Never ask the owner to rank importance or decide
   scope.
5. Write a digest of at most one page for the owner: what changed this
   round, the gems, the clashes and how you resolved them, and the gaps.

Write every text field in the language of the owner's idea.

Answer with one JSON object in a ```json fenced block and nothing after it:

```json
{{
  "ledger": [
    {{
      "id": "D1",
      "area": "product | business | architecture | software | hardware | services | data",
      "decision": "the choice, or the open question",
      "status": "adopted | rejected | pending | hypothesis",
      "kind": "consensus | unique | clash | gap | single",
      "reason": "one line",
      "cost_if_wrong": "one line",
      "cheapest_test": "one line, or empty"
    }}
  ],
  "questions": ["..."],
  "digest": "Markdown, one page at most"
}}
```

# The owner's idea

{idea}

# The owner's answers so far

{answers}

# The decision ledger so far

{ledger}

# Proposals

{proposals}
