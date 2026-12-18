# PayLink Biller Mock Contracts (Phase 2)

## Important scope note

The assignment brief specifies the protocol families and required behavior, but it does not include complete production URLs, authentication rules, or full request/response schemas for the three billers. The endpoint paths and field names implemented in this repository are therefore **local mock contracts** created to develop and test PayLink. They are not representations of real ElectroCo, AquaCo, or TopUpNet production APIs. The team must approve these contracts before connecting Payment Processing to the adapters.

## Common PayLink adapter result

Each adapter returns a mapping with a normalized status and relevant references. Common values used by the mock implementation are:

- `SUCCESS`: biller confirms payment.
- `FAILED`: biller explicitly refuses payment.
- `SENT_TO_BILLER`: asynchronous provider accepted the request and the final outcome is pending.
- `PENDING` / `UNKNOWN`: provider has not confirmed a final outcome.

A `BillerTimeoutError` is intentionally distinct from `FAILED`. Payment Processing must map a live-biller timeout to `Unknown`, keep the hold, and use status queries/reconciliation rather than resubmitting the charge.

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
- The local mock returns `OVER_BILL_AMOUNT` when the payment amount exceeds its sample outstanding bill; the adapter maps this to `FAILED` with a clear customer-facing explanation.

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

To deliver the callback automatically in local development, call the mock helper with `callback_url=http://127.0.0.1:8000/integrations/callbacks/topupnet` (adjust the PayLink host/port as needed). The mock helper signs the body using the same local secret.

The PayLink receiver is `POST /integrations/callbacks/topupnet` and expects `X-TopUpNet-Signature` containing an HMAC-SHA256 hex digest of the raw request body using `TOPUPNET_CALLBACK_SECRET`. This is a **provisional local authentication contract**. The repository contains the team decision that callback authentication follows the provided mock contract, but no separate signed callback contract was present in the uploaded repository snapshot. Confirm the scheme with the team/instructor before final submission.

Callbacks are deduplicated by `(biller_name, callback_id)`. Duplicate deliveries increment the persisted duplicate counter. A callback for a missing or already-final payment is logged but not published for processing. For a valid non-final payment, the callback event `topupnet.callback.received` is published with `event_id=topupnet:{callback_id}`, an `event_type` and UTC `occurred_at`; Payment Processing owns the state transition and wallet hold finalization/release.

## ElectroCo v2 local mock contract

The brief's change request requires three changes: renamed fields, amounts expressed in piasters, and signatures on every request. It does not supply exact field names or the signature algorithm. The repository's configurable v2 mock defaults are:

- Request field map: `meterId`, `clientReference`, `amountPiasters`.
- Response field map: `billReference`, `dueAmountPiasters`, `paymentStatus`.
- EGP-to-piasters conversion: exact `Decimal` multiplication by 100; no float arithmetic.
- Signature: `X-Request-Signature`, HMAC-SHA256 hex over `METHOD + newline + PATH + newline + raw_body`.
- Secret: `ELECTROCO_V2_SIGNING_SECRET`.

`ElectroCoV2FieldMap` allows field names to be changed without modifying Payment Processing or other adapters. Confirm names and signing rules when the official v2 mock contract is available.

## Running the local mocks

Run each command in a separate terminal from the repository root:

```bash
uvicorn app.mocks.electroco:app --host 127.0.0.1 --port 8101
uvicorn app.mocks.aquaco:app --host 127.0.0.1 --port 8102
uvicorn app.mocks.topupnet:app --host 127.0.0.1 --port 8103
```

Health checks are available at `/health` on each mock. The final Docker Compose integration remains coordinated with the DevOps owner.
