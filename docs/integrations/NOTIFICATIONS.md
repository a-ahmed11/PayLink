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
- `app/notifications/bootstrap.py`: wires local mock providers into the in-process event bus.
- `app/models/notifications.py`: SQLAlchemy persistence for notification delivery records.

## Event contract

Publish one of `payment.completed`, `payment.failed`, or `payment.unknown` with a mapping containing:

- `payment_reference` (required; canonical PayLink Payment ID per team decision A-06)
- `phone_number` for SMS
- `push_token` for Push
- `email` when email delivery is required
- `amount` and `reason` where relevant

The event publisher must not await a real provider call as part of committing the payment. The local event bus catches subscriber exceptions; the final deployment should move durable events to the team-selected broker or service split.

## Retry semantics

The first send is the initial attempt. `retry_count` starts at zero. Each call to `RetryNotificationCommand.execute()` consumes one of the three allowed retries. Successful delivery stops further attempts. A third failed retry changes the record to `Undelivered`.

The brief defines the retry count but not retry intervals. The worker/scheduler that invokes the retry command must agree its schedule with the DevOps owner.

## Event idempotency

A payment outcome event should carry a stable `event_id`, plus `event_type` and
`occurred_at`. For older publishers that omit `event_id`, the service derives a stable
fallback from `event_type` and the canonical payment reference. The derived value is
SHA-256 hashed and stored in `notifications.event_key`.

A unique database index on `(event_key, channel)` prevents the same event from creating
or sending the same channel notification more than once, including when two consumers
race to process a duplicate delivery. Existing records keep a nullable `event_key` so the
application can upgrade an existing SQLite database without rewriting historical rows.
