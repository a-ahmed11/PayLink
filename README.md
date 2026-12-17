# PayLink — Backend API

FastAPI + SQLAlchemy + SQLite student project.

## Run locally

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python check_tables.py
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
- SQLite is configured for local development. `create_all` creates missing tables but does not migrate existing schemas; delete/backup the local DB before schema resets, or introduce Alembic migrations.
- Wallet hold/release/charge ledger operations are designed to be integrated by the Payments owner; this module provides the ledger model and read path but does not independently expose payment hold endpoints.

## Phase 2 – Mohamed's implementation notes

The Biller Integration, Notifications, and Reconciliation implementation notes and local mock-server instructions are collected in [docs/README_mohamed.md](docs/README_mohamed.md). These modules use provisional local mock contracts where the assignment does not specify vendor endpoint paths, payload fields, or authentication details.

## update 
Mohamed's Phase 2 verification, remaining team dependencies, hard-case test matrix and pattern mapping are summarized in [docs/MOHAMED_PHASE2_COMPLETION.md](docs/MOHAMED_PHASE2_COMPLETION.md).



## GitHub and TDD history

The project ZIP includes its `.git` directory. It opens on branch
`mohamed/phase2-tdd-evidence`, with the existing GitHub remote configured as `origin`
(`https://github.com/a-ahmed11/PayLink.git`). The three TDD sequences are available in
the local commit history; see [docs/mohamed-tdd-evidence.md](docs/mohamed-tdd-evidence.md).
The branch has not been pushed. Review its commits before publishing with
`git push -u origin mohamed/phase2-tdd-evidence`.
