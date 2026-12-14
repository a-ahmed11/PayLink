# Mohamed – Phase 2 Independent Work Status

Updated: 2026-12-14

## Implemented in this working copy

### Biller Integration

- Shared asynchronous `BillerAdapter` interface and normalized integration exceptions.
- REST/JSON ElectroCo v1 adapter.
- SOAP-style XML AquaCo adapter with explicit over-bill error mapping.
- REST/JSON TopUpNet adapter that treats `accepted` as `SENT_TO_BILLER` rather than final success.
- Configurable ElectroCo v2 adapter with exact Decimal EGP-to-piaster conversion and a provisional HMAC-signed mock contract.
- Environment-driven adapter factory composition root.
- Timeout-aware HTTP helper with injected clients for deterministic tests.

### Mock Biller Servers

- Separate FastAPI mock apps for ElectroCo, AquaCo, and TopUpNet.
- Local ElectroCo v1/v2 endpoints, AquaCo XML endpoint, TopUpNet asynchronous status/callback helper.
- Mock-only behavior is documented separately from any actual external provider API contract.

### Callback Handling

- TopUpNet callback schema and HMAC signature verification.
- Persisted callback receipts and duplicate counting.
- Duplicate callbacks are ignored; callbacks for missing/final payments are logged and not published.
- Non-final valid callbacks publish `topupnet.callback.received`; Payment Processing still owns the state transition and wallet ledger operation.

### Notifications

- SMS, Push, Email provider protocol and local fake providers.
- Templates for Completed, Failed, and Unknown payment outcomes.
- SQLAlchemy notification persistence.
- Observer subscriber for payment outcome events.
- Three retries after the initial failed attempt for SMS/Email; Push retry is not assumed.
- Command Pattern for retry delivery.

### Reconciliation

- Decimal-safe CSV settlement parser.
- PayLink/settlement matching by the canonical PayLink Payment ID.
- Amount/status mismatch, duplicate settlement entry, unmatched biller entry, and missing settlement row detection.
- Reports, discrepancies, and Unknown-payment resolution candidates are persisted.
- API endpoints to submit a CSV and retrieve a report.
- Payment state and Wallet ledger changes are deliberately left to Payment Processing via returned resolution candidates.

### Pattern and project documentation

- Adapter, Factory, Observer and Command documentation.
- Joint ADR draft for event-driven Notifications/Reconciliation.
- Mock API contract documentation.
- Mohamed's Phase 2 prompt log draft.
- TDD evidence instructions (actual Red/Green/Refactor commits still need to be made in Git).

## Verification

- Baseline project tests before this work: 11 passed.
- Current working copy tests: **51 passed**.
- `python -m compileall -q app tests`: passed.
- Coverage for the full `app` package: **85% overall** in the latest local run. The combined `app.integrations`, `app.notifications`, and `app.reconciliation` packages also report **85%**.
- Pytest emitted six SQLite `ResourceWarning` messages about unclosed test connections; tests still passed. These should be cleaned up in the relevant fixtures.
- Ruff is configured in `pyproject.toml` and the GitHub Actions workflow, but could not be run in this environment because the Ruff package was not installed and package download was unavailable. Run `ruff check .` in the team environment before merge.
- Docker/Compose could not be executed in this environment because the Docker CLI is unavailable. The existing `docker-compose.yaml` still only runs the web service; final mock/broker Compose wiring belongs with Ahmed.

## Explicit dependencies still requiring team agreement

1. Payment Processing must consume `topupnet.callback.received` and apply the State Pattern plus Wallet/ledger outcome exactly once.
2. Payment Processing must consume reconciliation resolution candidates; this module does not directly change Payment state or Wallet ledger entries.
3. Ahmed must select/configure the final Message Broker (or an equivalent durable service split) and connect it to Docker Compose/CI/CD.
4. Team/instructor must confirm the missing provider mock contract details, including TopUpNet callback authentication and ElectroCo v2 field names/signature rules.
5. The 1/5/15-minute retry offsets are currently treated as offsets from the Unknown timestamp; confirm with the team before adding a scheduler.
6. Real SMS/Push/Email provider credentials and integration are not supplied; current providers are deterministic local mocks.
