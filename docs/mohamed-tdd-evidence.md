# Mohamed – TDD Evidence Checklist

This document is a record template and a guide. It does **not** claim that the existing Git history already proves Red–Green–Refactor. The Phase 2 implementation and tests in this ZIP were added to the current working snapshot; no fake historical commits were created.

The assignment requires at least three features whose actual commit history shows:

1. A failing test committed first (Red).
2. The minimum implementation committed next (Green).
3. A cleanup/refactor committed while keeping tests green (Refactor).

## Suggested features to use for a genuine TDD sequence

Choose a genuinely new change or a new edge case that is not already implemented. For example:

- a missing ElectroCo response-validation rule agreed by the team;
- an additional TopUpNet callback validation rule from the confirmed provider contract;
- a newly agreed reconciliation column alias or malformed-file rule.

Do not use a feature that is already implemented and then pretend the test preceded its implementation. Do not rewrite or backdate Git history to create the appearance of TDD.

## Record the real commits

Complete one row per feature only after the commits exist: