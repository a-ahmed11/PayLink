# PayLink Biller Mock Contracts (Phase 2)

## Important scope note

The assignment brief specifies the protocol families and required behavior, but it does not include complete production URLs, authentication rules, or full request/response schemas for the three billers. The endpoint paths and field names implemented in this repository are therefore **local mock contracts** created to develop and test PayLink. They are not representations of real ElectroCo, AquaCo, or TopUpNet production APIs. The team must approve these contracts before connecting Payment Processing to the adapters.

## Common PayLink adapter result

Each adapter returns a mapping with a normalized status and relevant references. Common values used by the mock implementation are:

- `SUCCESS`: biller confirms payment.
- `FAILED`: biller explicitly refuses payment.
- `SENT_TO_BILLER`: asynchronous provider accepted the request and the final outcome is pending.
- `PENDING` / `UNKNOWN`: provider has not confirmed a final outcome.

A `BillerTimeoutError` is intentionally distinct from `FAILED`. Payment Processing must map a live-biller timeout to `Unknown`, keep the hold, and use status queries/reconciliation rather than resubmitting the charge. Invalid local adapter input raises `BillerValidationError`, a dedicated `BillerIntegrationError` subtype that also remains compatible with `ValueError` callers. **Current integration dependency:** `app/payments/service.py` currently catches the base `BillerIntegrationError` and maps it to `Unknown`; because this new exception is a subtype, Rawan must add a more-specific `except BillerValidationError` before the generic catch and map invalid input to the agreed client-validation response. That Payment Service change was intentionally not made in Mohamed's adapter-owned files.

## ElectroCo v1 mock contract

Base URL: `http://127.0.0.1:8101`

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/inquiry` | Body: `meter_number`; returns `bill_reference`, `bill_amount`, `status` |
| POST | `/v1/payments` | Body: `payment_reference`, `meter_number`, `amount`; idempotent by payment reference |
| GET | `/v1/payments/{payment_reference}` | Query the result |

Amounts are decimal strings in EGP. The mock has a test-only `meter_number=FAIL` case to return a declined payment and `meter_number=not-found` for a missing meter.

## AquaCo SOAP-style XML mock contract

Base URL: `http://127.0.0.1:8102`

All operations use `POST /soap` with a simple XML envelope. The operation element is one of `InquiryRequest`, `PaymentRequest`, or `StatusRequest`.

- Inquiry fields: `AccountNumber`.
- Payment fields: `PaymentReference`, `AccountNumber`, `PaymentAmount`.
- Status fields: `PaymentReference`.
- Response values include `ResponseCode`, `Status`, `DueAmount`, `BillReference`, `BillerReference`, and `Message`.
- The local mock returns `OVER_BILL_AMOUNT` when the payment amount exceeds its sample outstanding bill; the adapter maps this to `FAILED` with a clear customer-facing explanation. It adds a default random 2–4 second delay to SOAP requests. Set `AQUACO_MOCK_DELAY_SECONDS=0` for fast automated tests or to a fixed value up to four seconds for local reproduction.

The exact SOAP envelope, namespaces, field casing, and biller error-code catalogue must be replaced if the instructor supplies a stricter mock-server contract.

## TopUpNet REST + callback mock contract

Base URL: `http://127.0.0.1:8103`

| Method | Path | Purpose |
|---|---|---|
| POST | `/topups` | Submit phone number, amount, and PayLink payment reference; returns `accepted` |
| GET | `/topups/{payment_reference}` | Query status |
| POST | `/mock/callback/{payment_reference}` | Local-only helper to create a sample success/failed callback payload; optionally pass `callback_url` to deliver it to PayLink |

The sample callback body is:

```json
{
  "callback_id": "CB-<payment_reference>",
  "payment_reference": "<PayLink payment id>",
  "status": "success",
  "reason": "Mock callback outcome"
}
```

For automatic callback delivery, set `TOPUPNET_MOCK_CALLBACK_URL` to `http://127.0.0.1:8000/integrations/callbacks/topupnet` for host-run development (or the Compose web service URL inside Docker). The mock sends a signed callback in a background task after accepting a top-up. `TOPUPNET_MOCK_AUTO_CALLBACK_STATUS` accepts `success` or `failed`; `TOPUPNET_MOCK_AUTO_CALLBACK_DELAY_SECONDS` controls the delay. The manual helper endpoint remains available for testing.

The PayLink receiver is `POST /integrations/callbacks/topupnet` and expects `X-TopUpNet-Signature` containing an HMAC-SHA256 hex digest of the raw request body using `TOPUPNET_CALLBACK_SECRET`. This is a **provisional local authentication contract**. The repository contains the team decision that callback authentication follows the provided mock contract, but no separate signed callback contract was present in the uploaded repository snapshot. Confirm the scheme with the team/instructor before final submission.

Callbacks are deduplicated by `(biller_name, callback_id)`. Duplicate deliveries increment the persisted duplicate counter. A callback for a missing or already-final payment is logged but not published for processing. For a valid non-final payment, the callback event `topupnet.callback.received` is published with `event_id=topupnet:{callback_id}`, an `event_type` and UTC `occurred_at`; Payment Processing owns the state transition and wallet hold finalization/release.

## ElectroCo v2 local mock contract

The brief's change request requires three changes: renamed fields, amounts expressed in piasters, and signatures on every request. It does not supply exact field names or the signature algorithm. The repository's configurable v2 mock defaults are:

- Request field map: `meterId`, `clientReference`, `amountPiasters`.
- Response field map: `billReference`, `dueAmountPiasters`, `paymentStatus`.
- EGP-to-piasters conversion: exact `Decimal` multiplication by 100; no float arithmetic.
- Signature: `X-Request-Signature`, HMAC-SHA256 hex over `METHOD + newline + PATH + newline + raw_body`.
- Secret: `ELECTROCO_V2_SIGNING_SECRET`.
- Status mapping trims whitespace and maps `paid` to `SUCCESS`.
- Payment and status-query responses include the normalized `amount` where supplied, plus `error_code` and `message` fields to align with the v1 adapter contract.
- Set `ELECTROCO_V2_MOCK_DELAY_MS` to add a v2 response delay and `ELECTROCO_V2_MOCK_FAIL=1` to force a mock payment failure; failure responses contain `errorCode` and `message`.

`ElectroCoV2FieldMap` allows field names to be changed without modifying Payment Processing or other adapters. Confirm names and signing rules when the official v2 mock contract is available.

## Running the local mocks

Run each command in a separate terminal from the repository root:

```bash
uvicorn app.mocks.electroco:app --host 127.0.0.1 --port 8101
uvicorn app.mocks.aquaco:app --host 127.0.0.1 --port 8102
uvicorn app.mocks.topupnet:app --host 127.0.0.1 --port 8103
```

Health checks are available at `/health` on each mock. The final Docker Compose integration remains coordinated with the DevOps owner.
