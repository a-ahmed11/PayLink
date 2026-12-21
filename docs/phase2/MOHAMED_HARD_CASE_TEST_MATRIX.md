# Mohamed – Phase 2 Hard Case Test Matrix

The assignment requires at least one automated test for every hard case. The tests are
spread across the Integration, Payment Processing, Wallet and Notifications owners. A
single module test is not described as proof of a full end-to-end case unless it actually
asserts the complete required outcome.

| # | Hard case | Automated test evidence in this repository | What the tests prove | Remaining coordination |
|---|---|---|---|---|
| 1 | Duplicate payment request | `tests/test_payment_service.py::test_process_payment_duplicate_idempotency_key_does_not_charge_twice`; `test_process_payment_concurrent_duplicate_requests` | Same idempotency key returns the prior result and does not create a second charge, including concurrent duplicates. | Rawan / Payment Processing owns the behavior. |
| 2 | ElectroCo timeout | `tests/integration/test_payment_notifications.py::test_electroco_timeout_keeps_funds_held_and_notifies_customer`; `tests/unit/integrations/test_electroco_real_timeout.py::test_electroco_12_second_mock_delay_exceeds_real_10_second_timeout` | Integration test proves the payment stays `Unknown`, funds remain held, and the customer receives an in-progress SMS; the live mock test separately proves the real adapter raises `BillerTimeoutError` when the mock exceeds the configured timeout. | The customer notification/hold path and the real network timeout are separate tests, not one live-server end-to-end test. |
| 3 | AquaCo refusal | `tests/integration/test_payment_notifications.py::test_aquaco_decline_releases_funds_and_sms_contains_biller_reason` | End-to-end mock-backed path proves the AquaCo over-bill/decline reason reaches the customer SMS and the existing Payment Processing/Wallet failure path releases the held amount. | Rawan / Moataz should review the cross-module financial path before merge. |
| 4 | Concurrent wallet payments | `tests/test_accounts_wallet_billers.py::test_concurrent_holds_cannot_spend_the_same_available_balance` | Two concurrent holds cannot spend the same available balance; at most one hold succeeds. | Moataz / Wallet owns this case. |
| 5 | SMS provider outage | `tests/unit/notifications/test_notification_retry_worker.py::test_running_worker_retries_failed_sms_automatically_to_undelivered`; `tests/integration/test_payment_notifications.py::test_sms_failure_does_not_reverse_successful_payment` | The running retry loop automatically executes three retries after the initial failed send and reaches `Undelivered`; a separate integration test proves SMS failure does not reverse a completed payment. `MOCK_SMS_FAIL=1` forces the local provider to fail. | Provider is a local mock; no real SMS credentials/provider have been connected. |
| 6 | Duplicate TopUpNet success callback | `tests/unit/integrations/test_topupnet_callbacks.py::test_duplicate_topupnet_callback_is_ignored_and_counted`; `tests/integration/test_callbacks_and_reconciliation_routes.py::test_duplicate_topupnet_callback_publishes_payment_event_only_once`; `tests/unit/payments/test_callback_consumer.py::test_duplicate_success_callback_does_not_capture_or_credit_twice` | Duplicate receipt is persisted/counted and ignored; only one integration event is published; Payment/Wallet consumer does not capture or credit twice. | Keep callback event ID stable when the final broker adapter is integrated. |
| 7 | Reconciliation mismatch | `tests/unit/reconciliation/test_reconciliation.py::test_failed_in_paylink_but_success_in_biller_is_flagged_not_overwritten`; `tests/integration/test_callbacks_and_reconciliation_routes.py::test_reconciliation_endpoint_persists_hard_case_7_report`; `test_reconciliation_publishes_report_and_mismatch_events` | Failed-in-PayLink / success-in-biller is persisted and published for support review; the payment is not silently overwritten. | Support review workflow and downstream consumer are team-level integration. |
| 8 | Add a new biller without changing existing modules | `tests/unit/integrations/test_new_biller_extensibility.py::test_new_biller_adapter_can_be_added_by_new_module_and_configuration`; `tests/integration/test_new_biller_payment_flow.py::test_new_biller_registered_from_config_can_complete_a_real_payment_flow` | The unit test proves factory extensibility; the integration test goes beyond registration and completes a payment using the newly configured adapter. | Repeat against the final team-integrated branch before tagging `final`. |

## Ownership boundary

Mohamed owns Biller protocol translation, callback ingestion, Notifications, Reconciliation
reports/events and the integration-side tests. Rawan owns Payment state transitions and
payment callback consumption; Moataz owns wallet ledger behavior; Ahmed owns the final
broker/Compose/CI deployment. The tests above cover module boundaries as well as the
existing cross-module test cases, but the final team merge still needs a complete run.

## Additional evidence added in the 2026-12-20 pass

- Duplicate settlement upload: `tests/integration/test_callbacks_and_reconciliation_routes.py::test_reuploading_same_settlement_file_returns_existing_report` proves the same biller/date/content returns the existing report rather than creating a duplicate.
- Unknown-payment resolution: `tests/integration/test_callbacks_and_reconciliation_routes.py::test_unknown_payment_resolution_updates_payment_wallet_and_applied_flag` proves the candidate delegates to Payment Processing, releases the hold for an explicit Failed outcome, and sets `applied=true`.
- TopUpNet automatic callback: `tests/unit/integrations/test_topupnet_mock.py::test_topupnet_mock_sends_callback_automatically_after_submit` verifies automatic background callback delivery and signature construction.
- ElectroCo v2: `tests/unit/integrations/test_electroco_v2.py` covers whitespace-trimmed `paid` status, normalized error fields, configurable delay/failure and the shared validation exception.

