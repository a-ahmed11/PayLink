# Mohamed – Phase 2 Independent Work Status

Updated: 2026-12-20

For the complete evidence, exact verification results and dependencies, see
[MOHAMED_PHASE2_COMPLETION.md](MOHAMED_PHASE2_COMPLETION.md).

## Implemented in the current working copy

### Biller Integration

- Shared asynchronous `BillerAdapter` contract and normalized integration exceptions.
- REST/JSON ElectroCo adapter.
- SOAP-style XML AquaCo adapter with explicit over-bill/error mapping.
- REST/JSON TopUpNet adapter that treats `accepted` as `SENT_TO_BILLER`, not final success.
- ElectroCo v2 adapter with configurable field mapping, exact `Decimal` EGP-to-piaster conversion and request signing for the local mock contract.
- Environment-driven adapter factory/composition root and timeout-aware HTTP helper.
- Separate FastAPI mock apps for ElectroCo, AquaCo and TopUpNet.

### Callback Handling

- TopUpNet callback schema, HMAC verification, persisted receipts and duplicate counting.
- Duplicate callbacks are ignored; callbacks for missing/final payments are not published for processing.
- Accepted callback events use `event_id=topupnet:{callback_id}`, `event_type` and UTC `occurred_at`.
- Payment Processing owns the state transition and wallet hold finalization/release.

### Notifications

- SMS, Push and Email provider abstraction plus local fake providers.
- Completed, Failed and Unknown message templates.
- SQLAlchemy notification persistence and Observer subscriber for payment outcome events.
- Three retries after the initial failed attempt for SMS/Email; Push retry is not assumed.
- `notification_retry_loop` starts/stops with FastAPI, polls every five seconds and calls `RetryNotificationCommand`. `MOCK_SMS_FAIL=1` forces SMS mock failures for testing.
- Stable event/channel idempotency key and unique database index added in the 2026-12-18 completion pass. Duplicate or concurrent redelivery does not send a second notification for the same source event and channel.

### Reconciliation

- Decimal-safe CSV settlement parser and canonical PayLink Payment ID matching.
- Amount/status mismatch, duplicate settlement row, unmatched biller entry and missing settlement row detection. `Failed` and `Refunded` are equivalent final failure outcomes; pre-biller states `Initiated`, `FundsHeld` and `Rejected` are not counted as missing settlement entries.
- Persisted reports, discrepancies and Unknown-payment resolution candidates.
- Daily comparison is scoped to the selected Cairo system day. Older Unknown payments remain eligible for settlement-based resolution, and older payment IDs explicitly present in the settlement file are still matched.
- API endpoints to submit a CSV, retrieve a report, and apply a confirmed `Unknown`-payment resolution through Payment Processing. Re-uploading the same biller/date/content returns the existing report.
- `reconciliation.report.created` and `reconciliation.mismatch.detected` are published only after report persistence.
- Payment state and Wallet ledger changes remain owned by Payment Processing/Wallet.

### Pattern and project documentation

- Detailed catalogue for Adapter, Factory, Strategy, Chain of Responsibility, Observer and Command.
- Pattern-to-folder mapping with ownership and precise state-machine classification.
- ADR-003 documents the RabbitMQ Compose backend and in-process test backend, while recording that publisher confirms, retry queues, DLQ and ACK-after-persist guarantees are not implemented.
- Updated hard-case matrix, prompt log, TDD evidence and changed-file manifest.

## Verification

- `python -m pytest -q` – **221 passed**.
- Coverage was not recalculated during the 2026-12-20 pass; the coverage figures in older handoff notes are historical.
- `python -m compileall -q app tests migrations` – passed.
- Alembic `upgrade head` passed against a fresh temporary SQLite database, including the new reconciliation source-hash column and unique index.
- Ruff was not run because the package could not be installed in this offline environment.
- Docker Compose and a broker-backed deployment were not run here.

## Explicit dependencies

1. The archive is checked out on `main`. The Git database contains `origin/mohamed/phase2-tdd-evidence` (14 commits ahead of this main snapshot: 10 code/test commits and four documentation commits). It is not merged into `main`; review through the team PR process.
2. RabbitMQ and all three biller mocks are defined in Compose, and the adapter declares durable queues and persistent messages. Ahmed/team still need to implement and verify publisher confirms, retry queues, dead-letter handling and acknowledgement only after successful persistence.
3. Payment Processing must keep consuming `topupnet.callback.received` and applying the State/Wallet transition exactly once.
4. Rawan must review the new Reconciliation apply endpoint: it delegates confirmed Unknown-payment outcomes to Payment Processing's existing state/Wallet handler. Authentication/authorization and support-role protection must be added before production use.
5. Rawan must catch `BillerValidationError` before the generic `BillerIntegrationError` catch in Payment Service. Otherwise validation errors are currently classified as `Unknown`; her file was not changed in this pass.
6. Instructor/team confirmation is needed for exact ElectroCo v2 field names/signing canonicalization and TopUpNet callback authentication. Current mock defaults are provisional.
7. Real SMS/Push/Email credentials and production provider integrations were not supplied.
8. ADR-003 records the current RabbitMQ implementation and its missing delivery guarantees; ADR-001/002 and the architecture quality analysis remain team/other-owner work.
9. Strategy, State and Chain implementations in Fees/Payment/Fraud are owned by Rawan; the catalogue documents the current code but does not reassign those responsibilities.
