# Notifications Module

## Scope

Implements the PayLink notification responsibilities in US-22 and US-23:

- SMS and Push notifications for completed and failed payments.
- A processing message for `Unknown` payments, explaining that the money remains held.
- Optional Email delivery when an email recipient is included in the event.
- Provider failures are stored separately from payment outcomes.
- SMS and Email get three retries after the initial failed attempt. After the third retry fails, the record becomes `Undelivered`.
- Push retries are deliberately not assumed: team decision A-16 says the SMS/Email retry rule does not automatically apply to Push.

## Structure

- `app/notifications/providers.py`: provider protocol and local fake providers.
- `app/notifications/templates.py`: payment outcome message templates.
- `app/notifications/service.py`: record creation, delivery and retry policy.
- `app/notifications/observer.py`: Observer subscriber for payment outcome events.
- `app/notifications/commands.py`: `RetryNotificationCommand` (Command Pattern).
- `app/notifications/bootstrap.py`: wires local mock providers and reads `MOCK_SMS_FAIL=1`.
- `app/notifications/retry_worker.py`: application-lifecycle worker that scans failed notifications.
- `app/main.py`: starts the worker at startup and cancels it at shutdown.
- `app/models/notifications.py`: SQLAlchemy persistence for notification delivery records.

## Event contract

Publish one of `payment.completed`, `payment.failed`, or `payment.unknown` with a mapping containing:

- `payment_reference` (required; canonical PayLink Payment ID per team decision A-06)
- `phone_number` for SMS
- `push_token` for Push
- `email` when email delivery is required
- `amount` and `reason` where relevant

The event publisher must not await a real provider call as part of committing the payment. The in-process bus catches subscriber exceptions. Compose can use RabbitMQ, but its consumer currently catches/logs handler exceptions and the delivery path has no configured retry queue or DLQ; see ADR-003. Do not treat broker mode as a complete recovery guarantee.

## Retry semantics

The first send is the initial attempt. `retry_count` starts at zero. Each call to
`RetryNotificationCommand.execute()` consumes one of the three allowed retries. Successful
delivery stops further attempts. A third failed retry changes the record to `Undelivered`.

`notification_retry_loop` runs while the FastAPI application is alive and polls every five
seconds by default. It creates a database session for each pass and closes it afterward.
The loop is cancelled and awaited during application shutdown. The five-second interval is
a local implementation choice; it is not specified by the assignment brief.

For a reproducible failure test, set `MOCK_SMS_FAIL=1` before starting the process. The
bootstrap reads this value at import/startup and configures the mock SMS provider to fail
all sends. The initial send plus three automatic retries should leave the SMS record as
`Undelivered`. Set `MOCK_SMS_FAIL=0` to restore successful mock sends. This flag does not
connect to or simulate a real SMS vendor.

## Event idempotency

A payment outcome event should carry a stable `event_id`, plus `event_type` and
`occurred_at`. For older publishers that omit `event_id`, the service derives a stable
fallback from `event_type` and the canonical payment reference. The derived value is
SHA-256 hashed and stored in `notifications.event_key`.

A unique database index on `(event_key, channel)` prevents the same event from creating
or sending the same channel notification more than once, including when two consumers
race to process a duplicate delivery. Existing records keep a nullable `event_key` so the
application can upgrade an existing SQLite database without rewriting historical rows.
