# PayLink — Backend API

FastAPI + SQLAlchemy + SQLite student project.

## Run locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for Swagger UI.

The SQLite database file `paylink.db` is created in the current working directory. Do not commit real customer data.

## Implemented API groups

- `POST /accounts/register` — create customer and empty wallet
- `GET /accounts/{user_id}` — retrieve customer
- `POST /accounts/{user_id}/verification` — apply verification decision
- `GET /wallets/{user_id}` — ledger-derived balances and recent ledger history
- `POST /wallets/{user_id}/topups` — simulated successful top-up
- `GET /billers` — active billers, services and required fields
- `POST /billers` — create biller (admin workflow placeholder; authentication not implemented)
- `PATCH /billers/{biller_id}` — update/disable biller
- `POST /billers/{biller_id}/services` — add service and required fields
- `PATCH /billers/services/{service_id}` — update/disable service
- `GET /billers/{biller_id}/services` — active services and required fields
- `GET /fees/calculateFee` — existing fee calculator

## Important scope notes

- Wallet balances are calculated from ledger entries, not stored balance columns.
- A top-up is simulated; `simulate_success: false` exercises the failure path and does not create a ledger credit. No real card gateway or agent settlement is connected.
- Verification endpoint accepts an `approved` decision as a simplified workflow. Identity verification and authentication/authorization are not implemented.
- Biller create/update endpoints are demonstration admin operations and currently have no role-based access control.
- SQLite is configured for local development. Alembic migrations are applied automatically during FastAPI startup; back up local data before manually resetting the database.
- Payment Processing coordinates wallet hold/capture/release ledger operations. Reconciliation resolution delegates to the existing Payment Processing recovery handler instead of duplicating wallet logic.

## Phase 2 – Mohamed's implementation notes

The Biller Integration, Notifications, and Reconciliation implementation notes and local mock-server instructions are collected in [docs/README_mohamed.md](docs/README_mohamed.md). These modules use provisional local mock contracts where the assignment does not specify vendor endpoint paths, payload fields, or authentication details.

## update 
Mohamed's Phase 2 verification, remaining team dependencies, hard-case test matrix and pattern mapping are summarized in [docs/MOHAMED_PHASE2_COMPLETION.md](docs/MOHAMED_PHASE2_COMPLETION.md).



## GitHub and TDD history

The project ZIP includes its `.git` directory. The checked-out branch in this archive is
`main`; the Git metadata also contains the remote-tracking ref
`origin/mohamed/phase2-tdd-evidence`. That ref has 14 commits not reachable from the
archived `main` snapshot: 10 code/test commits containing three Red–Green–Refactor
sequences plus the live timeout test, followed by four documentation/handoff commits.
The TDD commits are not merged into this `main` snapshot. Review the exact commits and
open a team-reviewed PR before merging; do not rewrite commit authors. The archived
remote-tracking ref is a Git snapshot and does not by itself verify the current live GitHub
state. See [docs/mohamed-tdd-evidence.md](docs/mohamed-tdd-evidence.md).
