# Mohamed's Phase 2 Work – PayLink

This page describes Mohamed's assigned modules and evidence. Mock provider payloads and
authentication rules are marked provisional wherever the Student Brief does not give a
complete external contract.

## Implemented modules

- [Biller integration and mock contracts](integrations/BILLER_MOCK_CONTRACT.md)
- [ElectroCo API v2 change manifest](integrations/ELECTROCO_V2_CHANGE_MANIFEST.md)
- [Notifications and retry policy](integrations/NOTIFICATIONS.md)
- [Reconciliation reports and events](integrations/RECONCILIATION.md)
- [Design pattern catalogue](patterns/PATTERN_CATALOG.md)
- [Pattern-to-folder mapping](patterns/PATTERN_FOLDER_MAPPING.md)
- [Event-driven ADR-003 decision](adr/ADR-003-event-driven-notifications-reconciliation.md)

## Evidence

- [Phase 2 completion summary and open dependencies](MOHAMED_PHASE2_COMPLETION.md)
- [Phase 2 final-report insert](PHASE2_FINAL_REPORT.md)
- [Detailed implementation status](MOHAMED_PHASE2_STATUS.md)
- [Eight hard-case test matrix](phase2/MOHAMED_HARD_CASE_TEST_MATRIX.md)
- [Prompt log](prompt-log.md)
- [TDD evidence and Git commit sequence](mohamed-tdd-evidence.md)
- [Changed-file manifest](MOHAMED_CHANGED_FILES.md)

## Local development quick start (Windows PowerShell)

From the repository root:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
```

Run whole-app coverage:

```powershell
python -m pytest -q --cov=app --cov-report=term-missing
```

Run coverage for Mohamed's modules:

```powershell
python -m pytest -q --cov=app.integrations --cov=app.notifications --cov=app.reconciliation --cov=app.events --cov-report=term
```

Run the three mock billers in separate terminals:

```powershell
uvicorn app.mocks.electroco:app --host 127.0.0.1 --port 8101
uvicorn app.mocks.aquaco:app --host 127.0.0.1 --port 8102
uvicorn app.mocks.topupnet:app --host 127.0.0.1 --port 8103
```

Run PayLink in another terminal:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for the OpenAPI interface.

## Handoff to Ahmed – mock ports and Compose environment

The three local mock servers use these fixed host ports:

| Mock service | Start command | Host port |
|---|---|---:|
| ElectroCo | `python -m uvicorn app.mocks.electroco:app --host 0.0.0.0 --port 8101` | `8101` |
| AquaCo | `python -m uvicorn app.mocks.aquaco:app --host 0.0.0.0 --port 8102` | `8102` |
| TopUpNet | `python -m uvicorn app.mocks.topupnet:app --host 0.0.0.0 --port 8103` | `8103` |

Run the commands in three separate terminals from the repository root. The existing
PowerShell commands above use the same ports; `python -m uvicorn` also works on
Linux/macOS. These are local mocks, not official third-party endpoints.

The following environment variables must be present in the `web` service in
`docker-compose.yaml` (and in `.env` for host-run development):

| Environment variable | Host-run value | Purpose |
|---|---|---|
| `ELECTROCO_BASE_URL` | `http://127.0.0.1:8101` | ElectroCo mock base URL. |
| `AQUACO_BASE_URL` | `http://127.0.0.1:8102` | AquaCo mock base URL. |
| `TOPUPNET_BASE_URL` | `http://127.0.0.1:8103` | TopUpNet mock base URL. |
| `TOPUPNET_CALLBACK_SECRET` | `replace-with-local-development-secret` | Local HMAC secret shared by the TopUpNet mock and callback receiver. |
| `ELECTROCO_V2_SIGNING_SECRET` | `replace-with-local-electroco-v2-secret` | Local signing secret for the ElectroCo v2 mock contract. |

Example `.env` values for host-run mocks:

```dotenv
ELECTROCO_BASE_URL=http://127.0.0.1:8101
AQUACO_BASE_URL=http://127.0.0.1:8102
TOPUPNET_BASE_URL=http://127.0.0.1:8103
TOPUPNET_CALLBACK_SECRET=replace-with-local-development-secret
ELECTROCO_V2_SIGNING_SECRET=replace-with-local-electroco-v2-secret
```

**Important for Docker Compose:** `127.0.0.1` inside the `web` container points back to the
`web` container, not to a sibling mock container. If Ahmed adds the mock servers as Compose
services named `electroco-mock`, `aquaco-mock`, and `topupnet-mock`, set the three base URLs
inside `web` to `http://electroco-mock:8101`, `http://aquaco-mock:8102`, and
`http://topupnet-mock:8103`. The two secrets should be passed through Compose from `.env`;
use local placeholders only and never commit real credentials. The existing Compose file
does not yet define those mock services, so this is a handoff contract for Ahmed, not a
claim that Compose wiring is complete.

The current application uses an in-process asynchronous event bus for local execution.
ADR-003 selects RabbitMQ as the production target; the broker adapter and Compose wiring
remain Ahmed's deployment task. The in-process bus remains useful for deterministic tests.

## Latest verification in this source snapshot (2026-12-18)

- 203 automated tests passed, including a live-server 12-second mock delay against the 10-second biller timeout.
- Whole `app` line coverage: 85%.
- Integrations, Notifications, Reconciliation and Events combined: 86%.
- The CI workflow retains its 70% domain-logic coverage gate; the exact local command did not finish during this final verification pass, so no percentage is claimed here.
- `compileall` passed. Ruff and Docker Compose were not run in this environment.
