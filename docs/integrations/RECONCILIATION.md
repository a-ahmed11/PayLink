# Reconciliation Module

## Scope

Implements US-26 against a biller's daily settlement CSV file. It compares PayLink payments and settlement entries using the canonical PayLink payment ID (team decision A-06), exact decimal amounts, and normalized statuses.

## CSV input contract

Required columns are `payment_reference`, `amount`, and `status`. Supported aliases include `reference`, `payment_ref`, `payment_id`, `amount_egp`, `payment_amount`, and `payment_status`.

Amounts are parsed with `Decimal`; float conversion is not used.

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
