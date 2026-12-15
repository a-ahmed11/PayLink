# Mohamed Phase 2 Change Manifest

This manifest describes the Mohamed-owned implementation and documentation in the delivered source snapshot and compares it with the uploaded baseline project snapshot(s) dated 2026-12-14. The earlier draft named `PayLink.zip`; the updated draft named `PayLink1.zip`. This manifest helps the team review changes before copying or merging them into the latest shared branch.

The archive is a clean source export; it excludes `.git`, local databases, coverage output, IDE state and Python/test caches.

## Existing project files updated

- `.env.example` – documents local callback and ElectroCo v2 mock secrets; notes that current database config is SQLite and does not consume the `DB_*` placeholders.
- `README.md` – links to Mohamed's Phase 2 setup, module documentation, verification summary and remaining team dependencies.
- `requirements.txt` – includes `pytest-cov` for local coverage reporting.
- `pyproject.toml` – contains Ruff configuration.
- `Dockerfile`, `docker-compose.yaml`, `.github/workflows/ci.yml` – project setup and team integration files present in the uploaded working snapshot; review ownership before merging these shared files.
- `app/main.py` – registers the callback and reconciliation routers, imports the models for SQLAlchemy metadata, and wires the local notification observer.
- `app/models/__init__.py` – imports the new callback, notification and reconciliation models so they are included in SQLAlchemy metadata.
- `app/integrations/__init__.py` – exports the adapter contracts, concrete adapters and normalized exceptions.
- `app/integrations/base_adapter.py` – standardizes the async adapter interface and shared integration errors.

## New application files

- `app/events/` – local asynchronous Observer-style event bus.
- `app/integrations/` – shared HTTP helper, configuration-driven factory composition, ElectroCo v1/v2, AquaCo and TopUpNet adapters, Unknown-payment status-query Command, and TopUpNet callback ingestion.
- `app/mocks/` – local FastAPI mock servers for ElectroCo, AquaCo and TopUpNet.
- `app/models/` – persisted biller callback, notification and reconciliation records.
- `app/notifications/` – provider abstractions, mock providers, templates, persistence/delivery/retry service, Observer subscriber and retry Command.
- `app/reconciliation/` – CSV parsing, amount/status matching, discrepancy/resolution schemas, persistence and API routes.
- `config/billers.json` – configuration-driven biller and adapter registration.

## New tests and strengthened tests

- `tests/integration/` – callback and reconciliation API route tests.
- `tests/unit/integrations/` – adapter, ElectroCo v2, Factory configuration, retry policy/Command, TopUpNet callback, TopUpNet mock-server and new-biller extensibility tests.
- `tests/unit/notifications/` – event bus, Observer, provider delivery and retry tests.
- `tests/unit/reconciliation/` – CSV reconciliation, persistence and resolution candidate tests.
- `tests/unit/integrations/test_new_biller_extensibility.py` – proves a distinct adapter can be loaded through a new module and configuration entry without changing Factory selection logic.
- `tests/integration/test_callbacks_and_reconciliation_routes.py` – includes a test proving duplicate TopUpNet callbacks publish the integration event only once; test database engines are disposed after use.
- `tests/unit/notifications/test_notification_observer.py` – includes an SMS provider outage isolation/retry test; test database engines are disposed after use.
- SQLite test fixture cleanup in callback, notification, reconciliation and Accounts/Wallet test files disposes test engines to avoid unclosed-connection ResourceWarnings.

## New and updated documentation

- `docs/MOHAMED_PHASE2_STATUS.md` – implementation status, verification results and integration dependencies.
- `docs/MOHAMED_PHASE2_COMPLETION.md` – implementation evidence, exact local results, open work and team dependencies.
- `docs/README_mohamed.md` – module links and local Windows quick start.
- `docs/integrations/` – provisional mock contracts, Notifications and Reconciliation documentation.
- `docs/patterns/` – Adapter, Factory, Observer and Command notes.
- `docs/patterns/PATTERN_FOLDER_MAPPING.md` – maps patterns to code folders and owners.
- `docs/adr/ADR-003-event-driven-notifications-reconciliation.md` – joint ADR draft for review with Ahmed.
- `docs/mohamed-phase2-prompt-log.md` – prompt log draft; verify tool/model/date details before final submission.
- `docs/prompt-log.md` – Phase 2 prompt/review summaries in the required prompt-log path; exact prompt/model/date details still require author confirmation.
- `docs/mohamed-tdd-evidence.md` – instructions and template for capturing real Red/Green/Refactor commits.
- `docs/phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md` – maps the eight hard cases to existing tests and cross-module gaps.

## Not included / not claimed as complete

- The archive intentionally excludes `.git`, `.env`, local SQLite database files, IDE state and Python/test caches. It is a source snapshot, not a Git branch or commit.
- No Git push, Pull Request or actual TDD commit sequence was created.
- Payment Processing still owns payment state transitions and wallet ledger finalization/release.
- Ahmed still owns the final durable broker choice, Docker Compose wiring for all components, CI coverage enforcement/reporting, local deployment and rollback.
- Rawan still owns Strategy, State and Chain of Responsibility implementation/documentation.
- Production Biller/API contracts and real SMS/Push/Email credentials were not included in the source brief; documented endpoint paths, fields and mock signatures are provisional local contracts.