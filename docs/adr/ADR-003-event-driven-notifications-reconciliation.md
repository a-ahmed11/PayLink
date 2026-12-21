# ADR-003: Event-Driven Communication for Notifications and Reconciliation

- **Status:** RabbitMQ is wired as the Docker Compose event transport; delivery hardening and team review remain incomplete. The in-process adapter remains the default for local tests.
- **Date:** 2026-12-20 (implementation status reviewed)
- **Decision owners:** Ahmed (DevOps/deployment) and Mohamed (Biller Integration/Notifications/Reconciliation).
- **Decision:** Use **RabbitMQ for Compose-based inter-module event delivery** and retain the in-process `AsyncEventBus` for deterministic tests and host-run development.

This ADR distinguishes code that exists from delivery guarantees that have not been implemented or verified. The presence of durable queues and persistent messages must not be interpreted as proof of publisher confirmation, retry queues, dead-letter handling, or transactional acknowledgement.

## Context

Payment outcomes, biller callbacks and settlement reports produce events consumed by Notifications and Reconciliation. Payment Processing must not wait for an external SMS/Email provider to decide the payment result. Callback and settlement events can be delivered more than once, so consumers must be idempotent. The event transport must not move payment-state or wallet-ledger ownership into Biller Integration or Reconciliation.

## Options considered

### Option A – In-process `AsyncEventBus`

- **Advantages:** Minimal infrastructure; fast deterministic tests; simple local debugging; no broker dependency for unit tests.
- **Trade-offs:** Events are not durable across process restarts; publishers and consumers share one process; it is not an independent inter-service transport.

### Option B – Redis Pub/Sub or Redis Streams

- **Advantages:** Lightweight deployment and low-latency delivery. Redis Streams can add persistence and consumer groups.
- **Trade-offs:** Plain Pub/Sub does not retain messages for disconnected consumers. Streams require separate retention, pending-entry and recovery decisions.

### Option C – RabbitMQ (selected)

- **Advantages:** Exchanges and queues support routing between independent consumers. Durable queue declarations and persistent messages are available in the current adapter.
- **Trade-offs:** Adds broker operations, credentials, monitoring and deployment ownership. Durability declarations alone do not establish end-to-end delivery guarantees; publisher, consumer, retry and recovery behavior must be verified.

### Option D – Direct synchronous service calls

- **Advantages:** Simplest initial control flow and easiest local tracing.
- **Trade-offs:** Tight coupling; external provider failures can increase payment latency; independent scaling and retries become harder.

## Decision and current implementation

The current `app/events/bus.py` supports two backends:

1. **Memory backend:** The default (`EVENT_BUS_BACKEND=memory`) and the backend used by ordinary tests.
2. **RabbitMQ backend:** Selected in `docker-compose.yaml` with `EVENT_BUS_BACKEND=rabbitmq`. The Compose file defines a RabbitMQ service and health check, connects the web container to it, and also defines the ElectroCo, AquaCo and TopUpNet mock services.

The RabbitMQ adapter currently declares a durable direct exchange (`paylink.events`), durable queues for subscribed event names, routing-key bindings, and persistent JSON messages. These pieces are implemented in `app/events/bus.py`.

**The following guarantees are not implemented or must not be claimed:**

- No application-managed retry queues or bounded retry policy for failed RabbitMQ consumers are declared.
- No dead-letter exchange/queue (DLX/DLQ) is configured.
- The publish path does not explicitly configure or verify a publisher-confirm workflow.
- The consumer catches and logs handler exceptions inside `message.process(requeue=False)`. The message-processing context can therefore acknowledge after the handler attempt even when a handler raised; this is **not** ACK-after-successful-persistence and does not guarantee that downstream work was committed before acknowledgement.
- A durable queue and persistent message do not alone prove end-to-end at-least-once delivery or eliminate message loss.

The Compose and broker paths were not started as part of the local verification recorded in this archive. A successful Docker/broker deployment and failure-recovery test remain required before describing the transport as production-ready.

## Event contracts

- `payment.completed`
- `payment.failed`
- `payment.unknown`
- `topupnet.callback.received`
- `reconciliation.report.created`
- `reconciliation.mismatch.detected`

Event envelopes should contain a stable `event_id`, `event_type`, UTC `occurred_at`, and the canonical payment reference or report ID where applicable. TopUpNet IDs are derived from the persisted callback ID. Reconciliation event IDs are derived from the committed report ID. Notification records deduplicate by source event and channel. The callback receipt uses a unique `(biller_name, callback_id)` key.

## Data ownership

- Payment Processing owns payment-state transitions and calls the Wallet operations for hold finalization/release.
- Biller Integration owns provider protocol translation and callback receipt/deduplication.
- Notifications owns notification records, providers and delivery retry state.
- Reconciliation owns settlement parsing, matching, report/discrepancy records and resolution candidates. It delegates a confirmed resolution to the existing Payment Processing handler; it does not reimplement wallet ledger rules.

## Consequences and remaining tasks

1. Ahmed/team must test the Compose broker path and decide the recovery policy for publish failures, consumer failures and poison messages.
2. Add explicit publisher-confirm behavior and verify it with broker-backed tests before relying on publish success.
3. Add bounded retry queues and a dead-letter route if required by the agreed reliability target.
4. Change consumer acknowledgement so handler failures are not acknowledged as successful; define what “persisted” means for each handler and coordinate database transaction boundaries.
5. Run duplicate, broker-restart, consumer-crash and poison-message tests, and document measured results rather than intended behavior.
6. Keep all consumers idempotent because duplicates remain possible.

Until those items are tested, this ADR records a **partially implemented RabbitMQ integration**, not a complete production-grade message-delivery guarantee.
