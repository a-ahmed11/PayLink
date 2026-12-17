# Mohamed – Start Here (PayLink Phase 2)

This source ZIP contains the PayLink project snapshot and Mohamed's Phase 2 implementation,
tests and handoff documentation. The separate `PayLink_Mohamed_TDD.bundle` contains the
actual Git branch with the three Red/Green/Refactor sequences; the ZIP itself does not carry
`.git` metadata.

## What is included

- Biller adapters for ElectroCo, AquaCo and TopUpNet, plus local mock servers.
- ElectroCo API v2 adapter and its file-level change manifest.
- TopUpNet callback receipt and stable event envelope.
- Notification providers, Observer, retry command and event/channel idempotency.
- Reconciliation parsing, persisted reports, mismatch events and resolution candidates.
- Pattern catalogue, ADR-003, Prompt Log, hard-case matrix and final-report insert.
- A live-server test that sends `X-Mock-Delay-Ms: 12000` and verifies the real 10-second
  adapter timeout raises `BillerTimeoutError`.

## Latest local verification (2026-12-18)

- Full test suite: **203 passed**.
- Whole `app` package line coverage: **85%**.
- Integrations + Notifications + Reconciliation + Events coverage: **86%**.
- Exact CI domain-logic coverage command: **79.47%** (70% minimum).
- `python -m compileall -q .`: passed.
- Real 12-second mock-delay timeout test: passed; the test took approximately 14.08 seconds
  including mock-server startup and raised `BillerTimeoutError` at the configured 10-second
  HTTP timeout.
- Ruff was not run because it is not installed in this environment.
- Docker Compose and RabbitMQ deployment were not run; these remain Ahmed/team integration
  tasks.

## Import the real TDD branch

Keep your team's existing `.git` directory. Place the TDD bundle beside the repository, then
run these commands from the repository root (adjust the bundle path if needed):

```bash
git bundle verify ../PayLink_Mohamed_TDD.bundle
git fetch ../PayLink_Mohamed_TDD.bundle refs/heads/mohamed/phase2-tdd-evidence:refs/heads/mohamed/phase2-tdd-evidence
git switch mohamed/phase2-tdd-evidence
git log --oneline --decorate -12
```

The branch contains nine commits forming three real test → implementation → cleanup
sequences, plus the live ElectroCo timeout test commit and documentation. Review the commits
before pushing or opening a Pull Request. Their author is recorded as **OpenAI Assistant**;
this history is not attributed to Mohamed. The branch has not been pushed to the team's
remote.

## Read these documents first

1. `docs/MOHAMED_PHASE2_COMPLETION.md`
2. `docs/mohamed-tdd-evidence.md`
3. `docs/prompt-log.md`
4. `docs/README_mohamed.md`
5. `docs/adr/ADR-003-event-driven-notifications-reconciliation.md`
6. `docs/integrations/ELECTROCO_V2_CHANGE_MANIFEST.md`
7. `docs/PHASE2_FINAL_REPORT.md`

## Remaining team / external dependencies

- Ahmed must review the RabbitMQ decision and implement the broker adapter/runtime wiring,
  Compose services, health checks, durable queues, retries and dead-letter handling.
- The three mock services are documented on ports 8101, 8102 and 8103, but the current
  Compose file does not yet run them as services.
- The official ElectroCo v2 field names/signature canonicalization and TopUpNet callback
  authentication rules must be confirmed; local mock contracts are explicitly provisional.
- Production SMS/Push/Email provider credentials were not supplied.
- The branch is local only. Push and PR review are still required for team GitHub evidence.
- The final team-wide report, demo video, remaining ADRs and architecture quality analysis
  are shared deliverables, not claims of Mohamed-only completion.
