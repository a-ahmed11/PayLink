# Moataz Phase 2 implementation notes

This implementation covers the assigned Accounts, Wallet and Biller Catalog scope (US-01 through US-07) using the repository's existing FastAPI + SQLAlchemy style and SQLite database.

## New modules

- `app/accounts/`: customer registration, customer lookup and verification decision.
- `app/wallet/`: wallet summary, ledger-derived balances, transaction history and simulated top-up.
- `app/billers/`: biller/service management and public catalog listing including required fields.
- `app/models/accounts.py`: User, Wallet, LedgerEntry and TopUp tables.
- `app/models/catalog.py`: Biller, BillerService and RequiredField tables.

## Financial ledger convention

Each ledger row records a non-negative amount, a bucket (`available` or `held`) and a direction (`credit` or `debit`). Available and held totals are calculated by summing credits minus debits for the respective bucket. A top-up creates one available-credit row. Payment processing should create paired ledger movements for holds (available debit + held credit), release (held debit + available credit), and successful charge (held debit). This lets the Payments module write movements without directly editing wallet balance fields.

## SQLite

`app/database.py` remains configured for `sqlite:///./paylink.db`. SQLite foreign-key enforcement is enabled. `Base.metadata.create_all()` creates missing tables for local development; it does not alter existing table structures. Back up an existing database before schema changes. The MySQL Docker service was removed from compose because this team confirmed SQLite is the project database.

## API endpoints

- `POST /accounts/register`
- `GET /accounts/{user_id}`
- `POST /accounts/{user_id}/verification` with `{ "approved": true|false }`
- `GET /wallets/{user_id}`
- `POST /wallets/{user_id}/topups` with amount, method (`SimulatedCard` or `AgentCash`) and optional `simulate_success`
- `GET /billers`
- `POST /billers`
- `PATCH /billers/{biller_id}`
- `POST /billers/{biller_id}/services`
- `PATCH /billers/services/{service_id}`
- `GET /billers/{biller_id}/services`

## Deliberate boundaries / integration work remaining

- Authentication and role-based authorization are not implemented. Biller management and verification decision routes are currently demo/admin operations and must be protected if auth is added by the team.
- Verification approval is accepted as a decision input; document/identity verification itself is outside this module.
- Top-up is a simulator, not a payment gateway integration.
- Payments owner must integrate hold/release/charge movements into the shared ledger convention above. The current Wallet module does not expose payment hold endpoints to avoid competing with the Payments owner.
- `create_all` is not a migration system. Add Alembic if the team requires schema upgrades without resetting local SQLite files.
- Existing Payment model uses `users`, `wallets`, and `services` integer primary keys; the new models deliberately use those table names and integer IDs for compatibility.
