# Mohamed – TDD Evidence Checklist

The tests in this branch cover adapter protocol mapping, timeout behavior, TopUpNet callback deduplication, notification retries, Observer delivery, and reconciliation mismatches. This document is a checklist, not a claim that Git already proves a Red–Green–Refactor commit sequence.

For at least three selected features, preserve the actual sequence in Git:

1. Commit the new failing test first (`test-first` commit).
2. Commit the minimal implementation that makes it pass (`implementation` commit).
3. Commit cleanup/refactoring while keeping the tests green (`refactor` commit).

Suggested features owned by Mohamed:

- ElectroCo timeout is raised distinctly and is not treated as a confirmed failure.
- Duplicate TopUpNet callback is ignored/logged after the first receipt.
- Failed SMS/Email delivery becomes Undelivered after three retries.
- Reconciliation flags PayLink Failed / biller Success without silently overwriting the payment state.

Example commit labels:

```text
test: add failing test for duplicate TopUpNet callbacks
feat: persist and deduplicate TopUpNet callback receipts
refactor: extract callback signature verification helper
```

Do not create fake historical commits. The actual commit history must show the tests were committed before their implementation.
