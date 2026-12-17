# ADR-003: Event-Driven Communication for Notifications and Reconciliation

- **Status:** RabbitMQ selected as the Phase 2 production target; Ahmed's deployment handoff and team integration review remain pending.
- **Date:** 2026-12-18
- **Decision owners:** Ahmed (DevOps/deployment) and Mohamed (Biller Integration/Notifications/Reconciliation).
- **Decision:** Use **RabbitMQ for production inter-module event delivery**. Keep the existing in-process `AsyncEventBus` as the local-development and automated-test adapter only.

> This records the selected implementation target for the team handoff. It does not claim Ahmed has already approved, deployed or configured RabbitMQ; confirm the choice during the team integration review. The Compose service, credentials, monitoring and broker adapter remain deployment work owned by Ahmed.

## Context

Payment outcomes, biller callbacks and settlement reports produce events consumed by Notifications and Reconciliation. Payment Processing must not wait for SMS/Email provider availability. Callback and settlement events can be delivered more than once, so consumers must be idempotent. The event transport must support independent consumers and must not move payment-state or wallet-ledger ownership into Biller Integration or Reconciliation.

## Options considered

### Option A – In-process `AsyncEventBus`

- **Advantages:** Minimal infrastructure; fast deterministic tests; simple local debugging; no broker dependency for unit tests.
- **Trade-offs:** Events are not durable across process restarts; publishers and consumers still share one process; no independent scaling; not appropriate as the production inter-service transport.

### Option B – Redis Pub/Sub or Redis Streams

- **Advantages:** Lightweight deployment, low-latency delivery and a familiar operational footprint. Redis Streams can add persistence and consumer groups.
- **Trade-offs:** Plain Pub/Sub does not retain messages for disconnected consumers. Streams introduce additional retention, consumer-group, pending-entry and recovery decisions. The team would still need to define dead-letter and retry conventions.

### Option C – RabbitMQ (selected)

- **Advantages:** Durable queues, publisher confirms, consumer acknowledgements, routing through exchanges, and dead-letter/retry queue patterns are directly suited to independent notification and reconciliation consumers. A failed consumer can be restarted without requiring the publisher to synchronously call it.
- **Trade-offs:** Adds a broker container/service, credentials, health checks, monitoring, queue/exchange declarations and operational ownership. Delivery is normally at-least-once, so consumers must tolerate duplicates; ordering is not globally guaranteed across competing consumers.

### Option D – Direct synchronous service calls

- **Advantages:** Simplest initial control flow and easiest local tracing.
- **Trade-offs:** Tight coupling; external provider failures can increase payment latency; payment orchestration becomes responsible for downstream availability; independent scaling and retries become harder.

## Decision and rationale

Use RabbitMQ for the production event transport. Define durable queues and explicit routing keys for the event types below. Consumers acknowledge a message only after their own work is safely persisted. Transient failures use bounded retry queues; messages that exceed the retry policy go to a dead-letter queue for inspection rather than being silently discarded.

Keep event schemas independent of RabbitMQ so the existing `AsyncEventBus` can implement the same publisher/subscriber contract in unit tests and host-run development. This avoids requiring a broker just to run deterministic tests while keeping production transport replaceable.

## Event contracts

- `payment.completed`
- `payment.failed`
- `payment.unknown`
- `topupnet.callback.received`
- `reconciliation.report.created`
- `reconciliation.mismatch.detected`

Each event envelope must contain a stable `event_id`, `event_type`, UTC `occurred_at`, and the canonical payment reference or report ID where applicable. TopUpNet event IDs are derived from the persisted callback ID. Reconciliation event IDs are derived from the committed report ID. Notification consumers deduplicate by the source event ID and channel. The callback receipt uses a unique `(biller_name, callback_id)` key.

## Data ownership

- Payment Processing owns payment state transitions and requests wallet hold finalization/release.
- Biller Integration owns provider protocol translation and callback receipt/deduplication.
- Notifications owns notification records, providers and delivery retry state.
- Reconciliation owns settlement parsing, matching, report/discrepancy records and resolution candidates. Payment Processing applies any approved payment/wallet resolution.

## Consequences and implementation tasks

1. Ahmed adds RabbitMQ to Compose/deployment, configures health checks and broker credentials, and defines durable exchanges/queues, bounded retry and dead-letter handling.
2. Payment Processing publishes the payment outcome events and consumes `topupnet.callback.received` through the same event contract.
3. Reconciliation publishes report/mismatch events only after the report transaction commits.
4. All consumers remain idempotent because RabbitMQ redelivery is expected; notification records use a stable event/channel key.
5. The present repository still runs `AsyncEventBus` in-process. The RabbitMQ adapter and runtime wiring are not implemented by this ADR alone and must be delivered and verified by Ahmed before claiming broker deployment complete.
