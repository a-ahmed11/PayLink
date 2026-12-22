# Mohamed – TDD Evidence (Phase 2)

The TDD and handoff commits are recorded in the Git database with author name `OpenAI Assistant`; this metadata has not been rewritten. Keep the AI-assisted work disclosure and verify the implementation as part of team review.

The archive's checked-out branch is `main`. Its Git object database also contains the
remote-tracking ref `origin/mohamed/phase2-tdd-evidence`, which is 14 commits ahead of
the archived `main` snapshot and is not merged into it. The ref contains three real
Red/Green/Refactor sequences (nine commits), one additional live timeout test commit, and
four subsequent documentation/handoff commits. The test/feature/refactor commit authors
and original commit IDs are preserved. A remote-tracking ref in this archive is a snapshot;
it does not prove the current live state of GitHub. Review the commits and use the team's
normal PR process before merging them into `main`.

## 1. TopUpNet duplicate callback event identity

Test: `tests/integration/test_callbacks_and_reconciliation_routes.py::test_duplicate_topupnet_callback_publishes_payment_event_only_once`

| Stage | Commit | Change / observed result |
|---|---|---|
| Red | `bf62fde` | Added assertions for deterministic `event_id` and UTC `occurred_at`. The test failed with `KeyError: 'event_id'`. |
| Green | `3be0be8` | Added `event_id=topupnet:{callback_id}` and `occurred_at`; targeted test passed. |
| Refactor | `8382bfa` | Extracted `_callback_event_payload`; targeted test remained green. |

## 2. Notification idempotency on event replay

Test: `tests/unit/notifications/test_notifications.py::test_replayed_payment_event_is_idempotent_across_service_instances`

| Stage | Commit | Change / observed result |
|---|---|---|
| Red | `14ff239` | Added a replay test using a newly created `NotificationService`. It failed because the duplicate event created notification IDs `1` and `2` and sent twice. |
| Green | `5d722f2` | Added a stable event key, unique `(event_key, channel)` constraint, duplicate lookup and concurrent-insert recovery. Targeted test and notification unit tests passed. |
| Refactor | `bd8ff5f` | Extracted deterministic event-key generation into `_event_key`; notification unit tests remained green. |

## 3. Reconciliation report and mismatch event publication

Test: `tests/integration/test_callbacks_and_reconciliation_routes.py::test_reconciliation_publishes_persisted_report_and_mismatch_events`

| Stage | Commit | Change / observed result |
|---|---|---|
| Red | `a432606` | Added assertions for both events and verified the report is visible from a separate DB session at publish time. The test failed because no events were published. |
| Green | `814d813` | Published `reconciliation.report.created` after report persistence and `reconciliation.mismatch.detected` when discrepancies exist. Targeted test passed. |
| Refactor | `d15133e` | Extracted `_report_event_envelope`; targeted test remained green. |

## Additional real timeout test

`tests/unit/integrations/test_electroco_real_timeout.py::test_electroco_12_second_mock_delay_exceeds_real_10_second_timeout` starts a live Uvicorn ElectroCo mock server, sends `X-Mock-Delay-Ms: 12000` over TCP, uses the adapter's real default `10.0` second timeout, and asserts `BillerTimeoutError`. It passed locally in approximately 14.08 seconds for the test process including mock startup. Commit: `5fd22ed`.

## Verification commands

```bash
python -m pytest -q tests/integration/test_callbacks_and_reconciliation_routes.py::test_duplicate_topupnet_callback_publishes_payment_event_only_once
python -m pytest -q tests/unit/notifications/test_notifications.py::test_replayed_payment_event_is_idempotent_across_service_instances
python -m pytest -q tests/integration/test_callbacks_and_reconciliation_routes.py::test_reconciliation_publishes_persisted_report_and_mismatch_events
python -m pytest -q tests/unit/integrations/test_electroco_real_timeout.py
```

All four targeted tests passed after their respective implementations. The historical commits retain their recorded authors. Do not rewrite author metadata to
conceal AI assistance; review the implementation and keep the required prompt/decision
log. The Git history and commit dates are preserved as they exist in the archive.

## Archive Git snapshot

At packaging time, `git branch --show-current` returned `main`;
`git rev-list --count main..origin/mohamed/phase2-tdd-evidence` returned `14`. The 14
commits are the ten code/test commits shown above plus `27589a8`, `bbca91f`, `af1ef77`
and `046688e`, which update/finalize documentation and the source handoff. No checkout,
merge, rebase, push or author rewrite was performed for this archive update.
