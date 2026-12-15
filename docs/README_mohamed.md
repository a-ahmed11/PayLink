# Mohamed's Phase 2 Work

This folder documents the independently implemented parts of Mohamed's Phase 2 responsibilities. Provider field names and authentication details that are not specified by the assignment are identified as provisional local mock contracts.

## Implemented modules

- Biller adapters and local provider contracts: [integrations/BILLER_MOCK_CONTRACT.md](integrations/BILLER_MOCK_CONTRACT.md)
- Notifications behavior and retry policy: [integrations/NOTIFICATIONS.md](integrations/NOTIFICATIONS.md)
- Settlement reconciliation: [integrations/RECONCILIATION.md](integrations/RECONCILIATION.md)
- Adapter and Factory patterns: [patterns/ADAPTER_FACTORY.md](patterns/ADAPTER_FACTORY.md)
- Observer and Command patterns: [patterns/OBSERVER_COMMAND.md](patterns/OBSERVER_COMMAND.md)
- Joint event-driven architecture ADR draft: [adr/ADR-003-event-driven-notifications-reconciliation.md](adr/ADR-003-event-driven-notifications-reconciliation.md)

## Evidence and status

- Implementation checklist and team dependencies: [MOHAMED_PHASE2_STATUS.md](MOHAMED_PHASE2_STATUS.md)
- Files added/updated against the uploaded ZIP: [MOHAMED_CHANGED_FILES.md](MOHAMED_CHANGED_FILES.md)
- Prompt log draft: [mohamed-phase2-prompt-log.md](mohamed-phase2-prompt-log.md)
- TDD evidence checklist: [mohamed-tdd-evidence.md](mohamed-tdd-evidence.md)
- Pattern-to-folder mapping: [patterns/PATTERN_FOLDER_MAPPING.md](patterns/PATTERN_FOLDER_MAPPING.md)
- Joint event-driven architecture ADR draft: [adr/ADR-003-event-driven-notifications-reconciliation.md](adr/ADR-003-event-driven-notifications-reconciliation.md)

## Evidence, tests and status

- Phase 2 completion summary and team dependencies: [MOHAMED_PHASE2_COMPLETION.md](MOHAMED_PHASE2_COMPLETION.md)
- Detailed implementation status: [MOHAMED_PHASE2_STATUS.md](MOHAMED_PHASE2_STATUS.md)
- Hard-case test matrix: [phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md](phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md)
- Files added/updated against the uploaded ZIP: [MOHAMED_CHANGED_FILES.md](MOHAMED_CHANGED_FILES.md)
- Prompt log: [prompt-log.md](prompt-log.md)
- TDD evidence template and procedure: [mohamed-tdd-evidence.md](mohamed-tdd-evidence.md)


## Local development quick start (Windows PowerShell)

From the repository root:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
The coverage command reports line coverage for the whole `app` package. The current working-copy result is 85%; CI coverage enforcement/reporting still needs to be aligned by the DevOps owner.
```markdown
python -m pytest -q --cov=app --cov-report=term
python -m coverage report --include="app/integrations/*,app/notifications/*,app/reconciliation/*,app/events/*"

Latest verification in this snapshot: 54 tests passed; 85% coverage for all `app` code; 86% combined coverage for Integrations, Notifications, Reconciliation and Events. Run the commands again after merging with teammates, because the result can change.


Run each mock server in a separate terminal:

```powershell
uvicorn app.mocks.electroco:app --host 127.0.0.1 --port 8101
uvicorn app.mocks.aquaco:app --host 127.0.0.1 --port 8102
uvicorn app.mocks.topupnet:app --host 127.0.0.1 --port 8103
```

Run PayLink in another terminal:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for the API. The current event bus is in-process and the final broker-backed Docker Compose setup is still an Ahmed/team integration task.
