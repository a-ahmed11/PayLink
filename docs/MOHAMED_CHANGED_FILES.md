# Mohamed Phase 2 Change Manifest

This manifest describes the Mohamed-owned source, tests and documentation included in
this final source snapshot. It does not claim that every file changed in the whole team
repository is owned by Mohamed; the shared working snapshot also contains team-owned
Accounts/Wallet, Biller Catalog, Fees/Payments, Docker and CI changes.

## Mohamed-owned application files

- `app/integrations/` – shared adapter interface, HTTP helper, ElectroCo v1/v2, AquaCo,
  TopUpNet, configuration-driven Factory/composition, status-query Command and callback
  ingestion.
- `app/mocks/` – local ElectroCo, AquaCo and TopUpNet mock servers.
- `app/events/` – asynchronous event bus with in-process and RabbitMQ backends; RabbitMQ delivery-hardening limits are documented in ADR-003.
- `app/notifications/` – providers, templates, persistence/delivery/retry service,
  Observer subscriber, retry Command, local bootstrap and the application-managed
  `retry_worker.py` loop.
- `app/reconciliation/` – settlement CSV parsing, report generation, discrepancy
  persistence, resolution candidates, idempotent report uploads, the confirmed resolution
  apply endpoint and report/mismatch event publishing.
- `app/models/integration.py`, `app/models/notifications.py`,
  `app/models/reconciliation.py` – persisted callback, notification and reconciliation
  records. Notification records include a stable event key and unique event/channel index;
  reconciliation reports include the source hash and unique biller/date/content index.
- `migrations/versions/0002_reconciliation_source_hash.py` – additive migration for
  idempotent settlement upload identity.
- `app/main.py` – applies Alembic migrations, starts both payment and notification retry
  workers with the application lifespan, and cancels them during shutdown. This file is
  shared with the application bootstrap and should be reviewed by the team.

## Mohamed-owned tests

- `tests/unit/integrations/` – adapters, ElectroCo v2, factory/config, new-biller
  extensibility, retry command, callback authentication/deduplication, mock contracts, and
  the live-server `X-Mock-Delay-Ms: 12000` / 10-second timeout test.
- `tests/unit/notifications/` – event bus, Observer, provider failure, retry and
  notification event idempotency.
- `tests/unit/reconciliation/` – CSV validation, matching, mismatch, persistence and
  resolution-candidate behavior.
- `tests/integration/test_callbacks_and_reconciliation_routes.py` – callback route,
  duplicate callback event publishing, reconciliation report persistence/events, duplicate
  settlement upload and Unknown-payment resolution.
- `tests/integration/test_payment_notifications.py` – AquaCo failure/refund/customer SMS
  and ElectroCo timeout/Unknown/customer SMS integration evidence.
- `tests/integration/test_new_biller_payment_flow.py` – full payment flow through an
  adapter registered from configuration.
- `tests/unit/notifications/test_notification_retry_worker.py` – running automatic SMS
  retry worker and `Undelivered` terminal state.

## Mohamed-owned documentation

- `docs/MOHAMED_PHASE2_COMPLETION.md`
- `docs/PHASE2_FINAL_REPORT.md`
- `docs/MOHAMED_PHASE2_STATUS.md`
- `docs/README_mohamed.md`
- `docs/integrations/`
- `docs/patterns/`
- `docs/adr/ADR-003-event-driven-notifications-reconciliation.md` (RabbitMQ adapter/Compose status and outstanding delivery guarantees)
- `docs/phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md`
- `docs/mohamed-tdd-evidence.md`
- `docs/mohamed-phase2-prompt-log.md`
- Phase 2 entries in `docs/prompt-log.md`

## ElectroCo v2 isolation

See [ELECTROCO_V2_CHANGE_MANIFEST.md](integrations/ELECTROCO_V2_CHANGE_MANIFEST.md) for
the exact v2-specific file list and the business modules that do not need v2-specific
changes.

## Team-owned shared files

The following are not claimed as Mohamed-owned deliverables and must be merged/reviewed
with their assigned owners:

- `.github/workflows/ci.yml`, `Dockerfile`, `docker-compose.yaml` – Ahmed / DevOps.
- Accounts, Wallet and Biller Catalog modules – Moataz.
- Payments, Fees, Commission and Fraud modules – Rawan.
- ADR-001, ADR-002 and the architecture quality analysis – assigned team members.

## Export contents and TDD Git history

The project archive includes the source tree, `.git` directory and configured remote.
The checked-out branch is `main`. The Git database also contains
`origin/mohamed/phase2-tdd-evidence`, which is 14 commits ahead of this `main` snapshot
(ten code/test commits plus four documentation/handoff commits). Those commits are not
merged into `main`; review and merge them through the team's PR process. The remote-tracking
ref is a snapshot and does not establish the current live GitHub state. Commit authors and
historical IDs were not rewritten.

Useful commands after extracting the ZIP:

```bash
git status --short --branch
git remote -v
git log --oneline --decorate -12
```

Do not push or merge without reviewing the exact 14 commits and opening the normal team
PR. This archive update did not perform a checkout, merge, rebase or push. The project keeps
the existing tracked files and remote configuration. Generated coverage output and Python
caches are excluded from the final handoff archive.
