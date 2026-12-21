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
- [Mohamed Phase 2 prompt and engineering decision log](mohamed-phase2-prompt-log.md)
- [Project-wide prompt log](prompt-log.md)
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
TOPUPNET_MOCK_CALLBACK_URL=http://127.0.0.1:8000/integrations/callbacks/topupnet
TOPUPNET_MOCK_AUTO_CALLBACK_STATUS=success
TOPUPNET_MOCK_AUTO_CALLBACK_DELAY_SECONDS=1.0
MOCK_SMS_FAIL=0
```

**Host-run mock behavior controls:** these variables can be placed in `.env`; the mock
processes load that file at startup.

| Variable | Example | Behavior |
|---|---|---|
| `TOPUPNET_MOCK_CALLBACK_URL` | `http://127.0.0.1:8000/integrations/callbacks/topupnet` | Automatically send callback after accepting a top-up. |
| `TOPUPNET_MOCK_AUTO_CALLBACK_STATUS` | `success` or `failed` | Select the callback outcome. |
| `TOPUPNET_MOCK_AUTO_CALLBACK_DELAY_SECONDS` | `1.0` | Delay before the automatic callback. |
| `MOCK_SMS_FAIL` | `1` | Force SMS mock sends to fail; the notification worker retries three times after the initial send. |
| `AQUACO_MOCK_DELAY_SECONDS` | unset | Defaults to a random 2–4 second delay; set `0` for fast tests. |
| `ELECTROCO_V2_MOCK_DELAY_MS` | `0` | Adds a delay to v2 inquiry, payment and status-query responses. |
| `ELECTROCO_V2_MOCK_FAIL` | `0` or `1` | Forces v2 payment failures when set to `1`. |

**Docker Compose:** run `docker compose up --build` from the repository root. Compose
starts `rabbitmq`, `electroco`, `aquaco`, `topupnet` and `web`, waits for their health checks,
and maps the API to `http://127.0.0.1:8081`. Inside the Compose network, the web app uses
`http://electroco:8101`, `http://aquaco:8102` and `http://topupnet:8103`. The TopUpNet mock
posts its automatic callbacks to `http://web:8080/integrations/callbacks/topupnet`. The
Compose environment selects `EVENT_BUS_BACKEND=rabbitmq`; host-run development defaults
to the in-process event bus. Use local-only placeholder secrets and never commit real
credentials. Payment Service currently classifies the `BillerValidationError` subtype as
`Unknown` through its generic integration-error catch; Rawan must add a specific catch before
that generic handler before final integration.

The RabbitMQ adapter declares a durable direct exchange, durable per-event queues and
persistent messages. It does **not** currently implement publisher-confirm verification,
retry queues, a dead-letter queue, or ACK-after-successful-persistence. The consumer catches
and logs handler exceptions, so broker mode must not be described as having complete retry
or recovery guarantees. See [ADR-003](adr/ADR-003-event-driven-notifications-reconciliation.md).

## Latest verification in this source snapshot (2026-12-20)

- 221 automated tests passed.
- `python -m compileall -q app tests migrations` passed.
- Alembic `upgrade head` passed against a fresh temporary SQLite database, including the reconciliation source-hash column and unique upload index.
- Ruff was not available in this environment. Docker Compose and a broker-backed run were not executed, so the RabbitMQ runtime path still needs a team integration test.
- Test coverage was not recalculated in this pass; older coverage figures are historical.
