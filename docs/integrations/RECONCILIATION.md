# Reconciliation Module

## Scope

Implements US-26 against a biller's daily settlement CSV file. It compares PayLink payments and settlement entries using the canonical PayLink payment ID (team decision A-06), exact decimal amounts, and normalized statuses.

## CSV input contract

Required columns are `payment_reference`, `amount`, and `status`. Supported aliases include `reference`, `payment_ref`, `payment_id`, `amount_egp`, `payment_amount`, and `payment_status`.

Amounts are parsed with `Decimal`; float conversion is not used.

The report query follows team decision A-17 and the existing Cairo business-day convention. It includes payments created during the selected `Africa/Cairo` day, older `Unknown` payments that may be resolved by a later settlement file, and any older payment ID explicitly present in the file. Older completed/failed payments from other days are not marked missing just because they are absent from today's file. The database stores payment timestamps as naive UTC values, so the route converts Cairo midnight boundaries to UTC before querying. This prevents a daily file from being compared against the full payment history.

## Report outcomes

- `matched_count`: entries with matching amount and outcome, including Unknown entries that produce a resolution candidate.
- `mismatch_count`: amount/status conflicts and duplicate settlement references.
- `unmatched_count`: settlement rows without a PayLink record plus PayLink records absent from the settlement file.
- `discrepancies`: persisted review items; a PayLink Failed / biller Success conflict is flagged, not silently overwritten. `Refunded` and `Failed` are treated as equivalent final failure outcomes for matching.
- `resolution_candidates`: explicit outcomes for Unknown payments when settlement confirms Success or explicitly reports Failed/Not Received.

## State ownership boundary

The reconciliation module does not directly update `Payment.status` or wallet ledger entries. It produces a resolution candidate for Payment Processing to apply through its state machine and wallet interface. This protects module ownership and prevents a settlement parser from creating an uncoordinated financial ledger movement.

A PayLink payment missing from a settlement file is only flagged; absence by itself does not prove the biller did not receive it. `Initiated`, `FundsHeld` and `Rejected` are excluded from missing-settlement discrepancies because these states have not reached the biller. Only an explicit settlement outcome can produce a Failed resolution candidate with `requires_wallet_release=true`.

Biller outcomes such as `refunded`, `failed`, `rejected` and `not_received` normalize to a final `Failed` outcome. PayLink `Refunded` and `Failed` are compared as the same financial outcome without rewriting their stored statuses. An `Unknown` payment can produce a resolution candidate when the settlement explicitly confirms success or non-receipt.

## API

- `POST /reconciliation/{biller_name}?settlement_date=YYYY-MM-DD` with the CSV text as the request body.
- `GET /reconciliation/reports/{report_id}` retrieves the persisted report, discrepancies and resolution candidates.
- `POST /reconciliation/reports/{report_id}/resolutions/{resolution_id}/apply` with JSON `{'confirmed': true}` applies one candidate. Only `Completed` and `Failed` targets are supported. The route delegates capture/release and payment-state work to the existing Payment Processing `_apply_result` handler, then sets `applied=true` after verifying the resulting state. Repeating an already-applied request is idempotent.

Settlement uploads are idempotent for the same biller, settlement date and exact CSV content. Re-uploading the same file returns the existing report with `duplicate_upload=true` and does not publish duplicate report/mismatch events.

These are demo backend endpoints. The resolution route requires an explicit `confirmed` value, but this is not a substitute for authentication, authorization or a support-role check. Add those controls before exposing financial resolution in a production environment. The endpoint also requires review by Rawan because it invokes Payment Processing's financial state handler.

## Events published after persistence

After a report has been committed, the Reconciliation API publishes
`reconciliation.report.created`. When the report contains one or more discrepancies, it
also publishes `reconciliation.mismatch.detected` with the discrepancy details. Both
messages include a stable report-based `event_id`, `event_type`, `occurred_at`, report ID,
biller and settlement totals.

The report is persisted before publishing. Subscribers should use the stable event ID for
deduplication. Actual delivery guarantees vary by event-bus backend; the current RabbitMQ
consumer does not yet provide a retry/DLQ or ACK-after-persist guarantee (see ADR-003).
Reconciliation delegates confirmed payment/wallet transitions to Payment Processing and
does not duplicate that financial logic.
