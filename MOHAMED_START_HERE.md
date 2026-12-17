# PayLink – Start Here (Mohamed Phase 2)

This project folder contains the PayLink source code, Mohamed's Phase 2 changes,
tests, documentation, and the Git repository metadata. The `.git` directory is included
in the project ZIP, so the TDD branch and its commit history are already inside the ZIP.
No additional Git history file is required.

## Open and run the project

1. Extract `PayLink_Mohamed_Final.zip`.
2. Open the extracted `PayLink` folder in Visual Studio Code.
3. Open a terminal in that folder and run:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
```

Start the API:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for the API documentation.

## Git and GitHub are preserved

- Current branch: `mohamed/phase2-tdd-evidence`.
- GitHub remote (`origin`): `https://github.com/a-ahmed11/PayLink.git`.
- The three Red/Green/Refactor sequences and their commit history are part of this repository.
- The branch is local in this ZIP; it has **not** been pushed to GitHub.
- The recorded commit author is `OpenAI Assistant`; review the changes and author information
  before publishing them as team work.

Useful checks:

```bash
git status --short --branch
git remote -v
git log --oneline --decorate -12
```

After the team reviews the branch, publish it with:

```bash
git push -u origin mohamed/phase2-tdd-evidence
```

This command is not run automatically. It publishes the branch to the configured GitHub
remote only when you choose to run it.

## Verified in this package

- Full automated test suite: **203 passed**.
- Whole `app` package line coverage: **85%**.
- Integrations + Notifications + Reconciliation + Events coverage: **86%**.
- `python -m compileall -q app tests`: passed.
- The live ElectroCo timeout test sends `X-Mock-Delay-Ms: 12000` and verifies the adapter's
  actual 10-second timeout raises `BillerTimeoutError`.
- The CI domain-coverage threshold is configured in the workflow, but its exact local
  coverage command did not finish during this final verification pass, so no percentage is
  claimed here for that metric.
- Ruff and Docker Compose/RabbitMQ deployment were not run in this environment.

## Read the Mohamed handoff

Start with `docs/README_mohamed.md`, then review:

1. `docs/MOHAMED_PHASE2_COMPLETION.md`
2. `docs/mohamed-tdd-evidence.md`
3. `docs/prompt-log.md`
4. `docs/adr/ADR-003-event-driven-notifications-reconciliation.md`
5. `docs/integrations/ELECTROCO_V2_CHANGE_MANIFEST.md`
6. `docs/PHASE2_FINAL_REPORT.md`

## Remaining team / external dependencies

- Ahmed must review the RabbitMQ decision and implement the broker adapter/runtime wiring,
  Compose services, health checks, durable queues, retries and dead-letter handling.
- The current Compose file does not start all three mock billers or RabbitMQ; their commands,
  ports and Compose environment variables are documented in `docs/README_mohamed.md`.
- Official ElectroCo v2 field names/signature canonicalization and TopUpNet callback
  authentication rules must be confirmed; local mock contracts are explicitly provisional.
- Production SMS/Push/Email provider credentials were not supplied.
- The team still owns the other ADRs, architecture quality analysis, final team report,
  demo video and final integration review.
