# Mohamed – Start Here (PayLink Phase 2)

This ZIP contains the PayLink source snapshot plus the Phase 2 completion work and evidence documents for Mohamed.

## What was added in this completion pass

- A real extensibility test for adding a distinct new Biller adapter through a new module and JSON configuration, without changing Factory selection logic.
- A route-level test proving a duplicate TopUpNet callback publishes the callback event only once.
- An Observer/Notification test proving an SMS outage does not escape the local event publisher and the notification becomes `Undelivered` after three retries.
- SQLite test-engine cleanup to remove test ResourceWarnings.
- Phase 2 Prompt Log summaries merged into the required `docs/prompt-log.md` location.
- Pattern-to-folder mapping, an eight-case test matrix, TDD evidence template, and a current completion/dependency report.

## Latest checks

```bash
python -m pytest -q
python -m pytest -q --cov=app --cov-report=term
python -m compileall -q app tests
```

Latest local result: **54 passed**, **85% overall app line coverage**, and **86% combined coverage** for Integrations, Notifications, Reconciliation and Events.

Ruff was not run because it is not installed in the build environment. Docker/Compose deployment was not run. Re-run the checks after team integration.

## Read these documents first

1. `docs/MOHAMED_PHASE2_COMPLETION.md`
2. `docs/phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md`
3. `docs/patterns/PATTERN_FOLDER_MAPPING.md`
4. `docs/mohamed-tdd-evidence.md`
5. `docs/prompt-log.md`
6. `docs/adr/ADR-003-event-driven-notifications-reconciliation.md`

## Important limitations

- This is a source ZIP, not a Git branch. It intentionally does not contain `.git`, local databases, secrets or cache files. Keep the real team's `.git` folder and use branches/Pull Requests when merging.
- The working snapshot includes some shared-team edits in Accounts, Wallet, Biller Catalog, Fees, Docker and CI. Check `docs/MOHAMED_CHANGED_FILES.md` and coordinate with those owners before replacing files in the team repository.
- TDD commit history is not fabricated. Three real Red/Green/Refactor sequences still need to be captured in Git.
- Payment state changes and wallet hold/release are owned by Payment Processing and Accounts/Wallet. The tests here prove Mohamed's integration boundaries, not the whole payment lifecycle.
- Strategy, State and Chain of Responsibility remain Rawan's patterns; they are not claimed as present in this snapshot.
- ElectroCo v2 and other mock endpoint/authentication details are provisional where the assignment brief does not publish a complete provider contract.
