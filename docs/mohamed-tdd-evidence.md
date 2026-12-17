# Mohamed – TDD Evidence (Phase 2)

The repository contains three real Red/Green/Refactor sequences on branch
`mohamed/phase2-tdd-evidence`. Each Red test was committed and run before its
implementation commit; a separate refactor commit followed with the tests remaining green.
The commits are local and present in this repository's Git object database. Push the branch
to the team's remote before using it as GitHub/PR evidence.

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

All four targeted tests passed after their respective implementations. The commit author is
recorded as **OpenAI Assistant** because the AI-assisted changes were created in this session;
review them before pushing or merging. The Git history is real and not backdated.
