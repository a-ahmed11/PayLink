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

## Wallet transaction safety

Wallet operations save their related ledger movements in one SQLAlchemy transaction. The service uses a small `_commit_or_rollback()` helper: it commits when the operation succeeds, and rolls back before re-raising an error if the commit fails. This prevents a failed save from leaving the SQLAlchemy session in a failed transaction state. With SQLite, `with_for_update()` does not provide row-level locking; it should not be treated as the concurrency protection for wallet operations.

## SQLite

`app/database.py` remains configured for `sqlite:///./paylink.db`. SQLite foreign-key enforcement is enabled. `Base.metadata.create_all()` creates missing tables for local development; it does not alter existing table structures. Back up an existing database before schema changes. The MySQL Docker service was removed from compose because this team confirmed SQLite is the project database.

## API endpoints

- `POST /accounts/register`
- `GET /accounts/{user_id}`
- `POST /accounts/{user_id}/verification` with `{ "approved": true|false }` (approval upgrades the customer to `Verified`; rejection leaves the current verification level unchanged, so a Basic customer stays Basic and an already Verified customer is not downgraded).
- `GET /wallets/{user_id}`
- `POST /wallets/{user_id}/topups` with amount, method (`SimulatedCard` or `AgentCash`) and optional `simulate_success`
- `GET /billers`
- `POST /billers`
- `PATCH /billers/{biller_id}`
- `POST /billers/{biller_id}/services` (optional `min_amount` and `max_amount`; defaults are 5.00 and 10000.00 EGP)
- `PATCH /billers/services/{service_id}` (can update `min_amount` and `max_amount`)
- `GET /billers/{biller_id}/services`

## Deliberate boundaries / integration work remaining

- Authentication and role-based authorization are not implemented. Biller management and verification decision routes are currently demo/admin operations and must be protected if auth is added by the team.
- Verification approval is accepted as a decision input; document/identity verification itself is outside this module. A rejected upgrade request does not change the current verification level.
- Top-up is a simulator, not a payment gateway integration.
- Payments owner must integrate hold/release/charge movements into the shared ledger convention above. The current Wallet module does not expose payment hold endpoints to avoid competing with the Payments owner.
- `create_all` is not a migration system. Add Alembic if the team requires schema upgrades without resetting local SQLite files.
- Existing Payment model uses `users`, `wallets`, and `services` integer primary keys; the new models deliberately use those table names and integer IDs for compatibility.

## Biller service payment limits

- Global defaults are stored in `app/config.py`: 5.00 EGP minimum and 10000.00 EGP maximum.
- Each `BillerService` stores its own `min_amount` and `max_amount`. When creating a service without custom limits, the global defaults are applied.
- Admins can override the limits when creating or updating a service. The API rejects a minimum greater than the maximum.
- These fields are catalog metadata. The Payments module must read the service limits and enforce them before processing a payment.
- Startup adds the two columns to an older local SQLite `services` table if they are missing, preserving existing service records.

## Biller Catalog validation and transaction safety

- A service name must be unique within its own biller. The check ignores surrounding spaces and letter case, so `Electricity` and ` electricity ` count as the same name for one biller. Different billers may use the same service name.
- The same duplicate-name rule is checked when creating a service and when renaming an existing service.
- Biller Catalog create/update operations use `_commit_or_rollback()`. If `commit()` raises an error, the session is rolled back before the error is re-raised.
- `ServiceUpdate` contains only editable service fields. `service_id` and `biller_id` are not accepted as update fields; extra input fields are ignored by the current Pydantic schema configuration.
