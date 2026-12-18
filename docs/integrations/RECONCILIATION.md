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
- `discrepancies`: persisted review items; a PayLink Failed / biller Success conflict is flagged, not silently overwritten.
- `resolution_candidates`: explicit outcomes for Unknown payments when settlement confirms Success or explicitly reports Failed/Not Received.

## State ownership boundary

The reconciliation module does not directly update `Payment.status` or wallet ledger entries. It produces a resolution candidate for Payment Processing to apply through its state machine and wallet interface. This protects module ownership and prevents a settlement parser from creating an uncoordinated financial ledger movement.

A PayLink payment missing from a settlement file is only flagged; absence by itself does not prove the biller did not receive it. Only an explicit settlement outcome can produce a Failed resolution candidate with `requires_wallet_release=true`.

## API

- `POST /reconciliation/{biller_name}?settlement_date=YYYY-MM-DD` with the CSV text as the request body.
- `GET /reconciliation/reports/{report_id}` retrieves the persisted report and discrepancy records.

The current endpoint is a demo backend endpoint; authorization for support-only reconciliation actions must be added with the team's authentication/authorization module.

## Events published after persistence

After a report has been committed, the Reconciliation API publishes
`reconciliation.report.created`. When the report contains one or more discrepancies, it
also publishes `reconciliation.mismatch.detected` with the discrepancy details. Both
messages include a stable report-based `event_id`, `event_type`, `occurred_at`, report ID,
biller and settlement totals.

The report is persisted before publishing. Event subscribers must treat delivery as
at-least-once and use the stable event ID for deduplication. Reconciliation does not change
Payment state or wallet ledger entries; resolution candidates remain owned by Payment
Processing.
