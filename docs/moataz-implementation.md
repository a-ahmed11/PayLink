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

`hold_funds`, `capture_funds`, and `release_funds` are implemented in
`app/wallet/service.py` and are used by the Payments service.

Each financial operation locks the wallet before reading its ledger balance.
Databases that support row locks use the wallet write operation as the
serialization point; SQLite obtains a write lock with a no-op wallet update
because SQLite ignores `SELECT ... FOR UPDATE`. This ensures two simultaneous
holds cannot both spend the same available balance.

`capture_funds` and `release_funds` are idempotent for the same payment
reference and same amount. A repeated capture returns the current balances
without adding another ledger row; a repeated release does the same. A
conflicting terminal action (capture after release, release after capture, or
the same action with a different amount) returns HTTP 409. Ledger writes are
committed together, and `_commit_or_rollback()` rolls back failed commits.

Concurrency tests use separate SQLAlchemy sessions and a file-backed SQLite
database. They cover two simultaneous holds against a balance sufficient for
only one payment, and simultaneous duplicate capture/release calls.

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

- Authentication is not implemented in this repository. Biller Catalog write
  operations (create/update biller, service, and promotion) now depend on
  `app.billers.authorization.require_admin`. It requires the authentication
  layer to set `request.state.authenticated_user` to the authenticated User
  object and checks `role == "Admin"`. It fails closed with 401 when no
  authenticated user is supplied and 403 for non-admin users. The team must
  connect this dependency to its real authentication middleware before
  administrative write APIs can be used. Public catalog reads and bill inquiry
  remain public. Registration intentionally does not allow creating an Admin.
- Verification approval is accepted as a decision input; document/identity verification itself is outside this module. A rejected upgrade request does not change the current verification level.
- Top-up is a simulator, not a payment gateway integration.
- The Payments service already calls `hold_funds`, `capture_funds`, and
  `release_funds` using the shared ledger convention. The wallet service
  functions are internal service contracts; no separate public wallet payment
  endpoints are exposed.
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


## Wallet service contract for Callback and Reconciliation

- Canonical PayLink payment reference: `str(payment.payment_id)`. This is the
  value already sent to billers as `payment_reference`, accepted by the
  TopUpNet callback schema, and used by reconciliation CSV matching.
- Wallet operation amount: `payment.total_amount` (bill amount plus PayLink
  fee). This is the amount reserved by `hold_funds` and must be passed unchanged
  to `capture_funds` or `release_funds` for that reference.
- Biller settlement amount: `payment.amount` (the bill amount, excluding the
  PayLink fee). `ReconciliationService.payment_snapshot` deliberately compares
  this value with the biller's settlement CSV amount. Do not pass this amount
  to wallet capture/release.
- Callback payload currently identifies the payment with `payment_reference`
  and reports the outcome; it does not carry a trusted amount. The callback
  handler must load the Payment row and use its stored `wallet_id` and
  `total_amount` when it invokes the wallet service. Never trust an amount
  supplied by a callback to decide how much wallet money to capture or release.
- Duplicate deliveries with the same callback ID are persisted once by the
  unique `(biller_name, callback_id)` constraint. Different callback IDs for
  the same payment can still produce more than one event; the wallet service
  therefore also enforces idempotency by payment reference and terminal action.
