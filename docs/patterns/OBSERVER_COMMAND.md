# Design Patterns: Observer and Command

## Observer Pattern

**Problem:** Payment Processing must trigger customer notifications without depending directly on SMS, Push, or Email provider code.

**Solution:** `AsyncEventBus` supports event publishers and subscribers. `NotificationObserver` subscribes to `payment.completed`, `payment.failed`, and `payment.unknown`, then delegates to `NotificationService`.

**AI implementation prompt:** "Implement an Observer-style event bus so payment outcome events can notify a separate notification module. Subscriber/provider failures must not reverse or block the payment result. Keep the event payload explicit and test subscribers independently."

**Critique / corrections:** Direct provider calls inside Payment Processing were avoided. The local in-process bus is a development bridge, not a durable broker. Final Phase 2 deployment must integrate the team-selected message broker or an equivalent service split. Event consumers must be idempotent for duplicate delivery. At-least-once behavior is a deployment guarantee that must be implemented and verified; the current RabbitMQ limitations are listed in ADR-003.

**Final code:** `app/events/bus.py`, `app/notifications/observer.py`, `app/notifications/bootstrap.py`.

## Command Pattern

**Problem:** Retry operations should be explicit, repeatable units that a worker/scheduler can invoke independently.

**Solution:** `RetryNotificationCommand` encapsulates one notification retry; `QueryBillerStatusCommand` encapsulates a safe biller status query. `UnknownPaymentRetryPolicy` exposes the brief's 1/5/15-minute retry plan.

**AI implementation prompt:** "Use Command Pattern for retry operations. Each command should encapsulate one action, expose execute(), be unit-testable, and never resubmit a payment when the retry requirement is only to query an Unknown payment's status."

**Critique / corrections:** Retrying a payment POST was rejected. Biller retry commands only call `query_status`. Notification retries apply only to SMS/Email per team decision A-16; Push retry policy is left separate. The scheduler and retry timing integration remain with DevOps/payment workflow coordination.

**Final code:** `app/integrations/retry_commands.py`, `app/notifications/commands.py`, `app/notifications/service.py`.
