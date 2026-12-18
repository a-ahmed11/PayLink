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
- `app/events/` – asynchronous in-process Observer event bus.
- `app/notifications/` – providers, templates, persistence/delivery/retry service,
  Observer subscriber, retry Command and local bootstrap.
- `app/reconciliation/` – settlement CSV parsing, report generation, discrepancy
  persistence, resolution candidates, API endpoints and report/mismatch event publishing.
- `app/models/integration.py`, `app/models/notifications.py`,
  `app/models/reconciliation.py` – persisted callback, notification and reconciliation
  records. Notification records include a stable event key and unique event/channel index.
- `app/main.py` – registers module routes/models and applies the notification event-key
  schema upgrade for an existing SQLite database. This file is shared with the application
  bootstrap and should be reviewed by the team.

## Mohamed-owned tests

- `tests/unit/integrations/` – adapters, ElectroCo v2, factory/config, new-biller
  extensibility, retry command, callback authentication/deduplication, mock contracts, and
  the live-server `X-Mock-Delay-Ms: 12000` / 10-second timeout test.
- `tests/unit/notifications/` – event bus, Observer, provider failure, retry and
  notification event idempotency.
- `tests/unit/reconciliation/` – CSV validation, matching, mismatch, persistence and
  resolution-candidate behavior.
- `tests/integration/test_callbacks_and_reconciliation_routes.py` – callback route,
  duplicate callback event publishing, Reconciliation report persistence and report/mismatch
  events.

## Mohamed-owned documentation

- `docs/MOHAMED_PHASE2_COMPLETION.md`
- `docs/PHASE2_FINAL_REPORT.md`
- `docs/MOHAMED_PHASE2_STATUS.md`
- `docs/README_mohamed.md`
- `docs/integrations/`
- `docs/patterns/`
- `docs/adr/ADR-003-event-driven-notifications-reconciliation.md` (RabbitMQ target decision; broker wiring assigned to Ahmed)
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

The single project ZIP includes the source tree and the `.git` directory. It therefore
preserves the current branch, the three Red/Green/Refactor sequences, the commit history,
and the configured GitHub remote. The Git history is part of the project repository itself.

- Current branch: `mohamed/phase2-tdd-evidence`.
- Remote `origin`: `https://github.com/a-ahmed11/PayLink.git`.
- The branch has not been pushed to GitHub.
- Commits are authored as `OpenAI Assistant`; review author information and code before
  publishing or merging them.

Useful commands after extracting the ZIP:

```bash
git status --short --branch
git remote -v
git log --oneline --decorate -12
```

After team review, the branch can be published with:

```bash
git push -u origin mohamed/phase2-tdd-evidence
```

The project keeps the existing tracked files and GitHub remote configuration. Generated
coverage output and Python caches are not part of the handoff.
