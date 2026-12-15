# Mohamed – Phase 2 Independent Work Status

Updated: 2026-12-14

For the concise completion summary, dependency list and local verification commands, see [MOHAMED_PHASE2_COMPLETION.md](MOHAMED_PHASE2_COMPLETION.md).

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

- Separate FastAPI mock apps for ElectroCo, AquaCo and TopUpNet.
- Local ElectroCo v1/v2 endpoints, AquaCo XML endpoint and TopUpNet asynchronous status/callback helper.
- Mock-only behavior is documented separately from any actual external provider API contract.

### Callback Handling

- TopUpNet callback schema and HMAC signature verification.
- Persisted callback receipts and duplicate counting.
- Duplicate callbacks are ignored; callbacks for missing/final payments are logged and not published.
- Non-final valid callbacks publish `topupnet.callback.received`; Payment Processing still owns the state transition and wallet ledger operation.
- Route-level test proves only the first accepted duplicate callback publishes `topupnet.callback.received`.

### Notifications

- SMS, Push and Email provider protocol plus local fake providers.
- Templates for Completed, Failed and Unknown payment outcomes.
- SQLAlchemy notification persistence.
- Observer subscriber for payment outcome events.
- Three retries after the initial failed attempt for SMS/Email; Push retry is not assumed.
- Command Pattern for retry delivery.
- Test proves failed SMS delivery does not escape the local event publisher and becomes `Undelivered` after three retries.

### Reconciliation

- Decimal-safe CSV settlement parser.
- PayLink/settlement matching by the canonical PayLink Payment ID.
- Amount/status mismatch, duplicate settlement entry, unmatched biller entry and missing settlement row detection.
- Reports, discrepancies and Unknown-payment resolution candidates are persisted.
- API endpoints to submit a CSV and retrieve a report.
- Payment state and Wallet ledger changes are deliberately left to Payment Processing via returned resolution candidates.

### Pattern and project documentation

- Adapter, Factory, Observer and Command documentation.
- Pattern-to-folder mapping with explicit ownership and missing team patterns noted.
- Joint ADR draft for event-driven Notifications/Reconciliation.
- Mock API contract documentation.
- Phase 2 prompt summaries in the required `docs/prompt-log.md` path.
- TDD evidence template clearly distinguishes required future commit evidence from existing tests.
- Hard-case test matrix maps existing tests and outstanding cross-module work.

## Verification

Two verification snapshots are retained here so the different results in the reviewed drafts are not mistaken for one run:

- Earlier working-copy run: `python -m pytest -q` – **51 passed**; overall `app` coverage **85%**; combined Integrations, Notifications and Reconciliation coverage **85%**. Pytest emitted six SQLite `ResourceWarning` messages about unclosed test connections.
- Later working-copy run on 2026-12-14: `python -m pytest -q` – **54 passed**; overall `app` line coverage **85%**; combined `app.integrations`, `app.notifications`, `app.reconciliation` and `app.events` coverage **86%**. This run completed without the SQLite ResourceWarnings seen in the earlier snapshot.
- `python -m compileall -q app tests` – passed in the recorded local run.
- Ruff is configured in `pyproject.toml` and the GitHub Actions workflow; run `ruff check .` in the team environment before merge.
- Docker/Compose final end-to-end deployment was not verified in the recorded environment. The existing `docker-compose.yaml` runs the web service; final mock/broker Compose wiring, health check and rollback remain Ahmed/team work.

## Explicit dependencies still requiring team agreement

1. Payment Processing must consume `topupnet.callback.received` and apply the State Pattern plus Wallet/ledger outcome exactly once.
2. Payment Processing must consume reconciliation resolution candidates; this module does not directly change Payment state or Wallet ledger entries.
3. Ahmed must select/configure the final Message Broker (or an equivalent durable service split) and connect it to Docker Compose/CI/CD.
4. Team/instructor must confirm missing provider mock contract details, including TopUpNet callback authentication and ElectroCo v2 field names/signature rules.
5. The 1/5/15-minute retry offsets are currently treated as offsets from the Unknown timestamp; confirm that interpretation with the team before adding a scheduler.
6. Real SMS/Push/Email provider credentials and integration are not supplied; current providers are deterministic local mocks.
7. Genuine Red–Green–Refactor commit history for three features still needs to be captured in Git; the evidence template does not pretend the history already exists.
8. Strategy, State and Chain of Responsibility patterns are assigned to Rawan and are not claimed as implemented in this Mohamed-owned snapshot.