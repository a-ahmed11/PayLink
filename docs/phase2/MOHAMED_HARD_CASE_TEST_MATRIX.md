# Mohamed – Phase 2 Hard Case Test Matrix

The assignment requires at least one automated test for every hard case. The tests are
spread across the Integration, Payment Processing, Wallet and Notifications owners. A
single module test is not described as proof of a full end-to-end case unless it actually
asserts the complete required outcome.

| # | Hard case | Automated test evidence in this repository | What the tests prove | Remaining coordination |
|---|---|---|---|---|
| 1 | Duplicate payment request | `tests/test_payment_service.py::test_process_payment_duplicate_idempotency_key_does_not_charge_twice`; `test_process_payment_concurrent_duplicate_requests` | Same idempotency key returns the prior result and does not create a second charge, including concurrent duplicates. | Rawan / Payment Processing owns the behavior. |
| 2 | ElectroCo timeout | `tests/unit/integrations/test_biller_adapters.py::test_electroco_timeout_is_not_treated_as_failure`; `tests/test_payment_service.py::test_process_payment_timeout_keeps_funds_held` | Adapter raises a timeout distinctly; Payment Processing records `Unknown` and keeps the amount held. | Team should verify the configured mock delay matches the brief's 12-second scenario. |
| 3 | AquaCo refusal | `tests/unit/integrations/test_biller_adapters.py::test_aquaco_adapter_xml_inquiry_payment_and_overpayment_mapping`; `tests/test_payment_service.py::test_process_payment_failure_releases_held_funds`; `tests/integration/test_payment_notifications.py::test_payment_outcome_reaches_notification_observer` | AquaCo refusal mapping is tested; Payment Processing's confirmed-failure path releases held funds; failure events reach Notifications. The cases are covered across modules, not by one end-to-end test using the live AquaCo mock. | Rawan / Moataz should confirm the final integrated AquaCo failure path together. |
| 4 | Concurrent wallet payments | `tests/test_accounts_wallet_billers.py::test_concurrent_holds_cannot_spend_the_same_available_balance` | Two concurrent holds cannot spend the same available balance; at most one hold succeeds. | Moataz / Wallet owns this case. |
| 5 | SMS provider outage | `tests/integration/test_payment_notifications.py::test_sms_failure_does_not_reverse_successful_payment`; `tests/unit/notifications/test_notification_observer.py::test_sms_outage_does_not_escape_publisher_and_retries_to_undelivered`; `tests/unit/notifications/test_notifications.py::test_sms_is_marked_undelivered_after_three_retries_but_push_is_separate` | Payment remains completed despite SMS failure; initial send plus three failed retries ends as `Undelivered`; Push retry is not assumed. | Final external SMS provider and broker behavior require team credentials / deployment. |
| 6 | Duplicate TopUpNet success callback | `tests/unit/integrations/test_topupnet_callbacks.py::test_duplicate_topupnet_callback_is_ignored_and_counted`; `tests/integration/test_callbacks_and_reconciliation_routes.py::test_duplicate_topupnet_callback_publishes_payment_event_only_once`; `tests/unit/payments/test_callback_consumer.py::test_duplicate_success_callback_does_not_capture_or_credit_twice` | Duplicate receipt is persisted/counted and ignored; only one integration event is published; Payment/Wallet consumer does not capture or credit twice. | Keep callback event ID stable when the final broker adapter is integrated. |
| 7 | Reconciliation mismatch | `tests/unit/reconciliation/test_reconciliation.py::test_failed_in_paylink_but_success_in_biller_is_flagged_not_overwritten`; `tests/integration/test_callbacks_and_reconciliation_routes.py::test_reconciliation_endpoint_persists_hard_case_7_report`; `test_reconciliation_publishes_report_and_mismatch_events` | Failed-in-PayLink / success-in-biller is persisted and published for support review; the payment is not silently overwritten. | Support review workflow and downstream consumer are team-level integration. |
| 8 | Add a new biller without changing existing modules | `tests/unit/integrations/test_new_biller_extensibility.py::test_new_biller_adapter_can_be_added_by_new_module_and_configuration` | A separate adapter and configuration entry can be registered without editing Factory selection logic or Payment Processing. | Repeat against the final integrated branch before tagging `final`. |

## Ownership boundary

Mohamed owns Biller protocol translation, callback ingestion, Notifications, Reconciliation
reports/events and the integration-side tests. Rawan owns Payment state transitions and
payment callback consumption; Moataz owns wallet ledger behavior; Ahmed owns the final
broker/Compose/CI deployment. The tests above cover module boundaries as well as the
existing cross-module test cases, but the final team merge still needs a complete run.
