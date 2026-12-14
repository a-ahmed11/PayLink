# ADR-003: Event-Driven Communication for Notifications and Reconciliation

- **Status:** Proposed – joint review by Ahmed (DevOps) and Mohamed (Integrations/Notifications/Reconciliation)
- **Date:** 2026-12-14
- **Decision owners:** Ahmed + Mohamed

## Context

Payment outcomes and biller callbacks produce events that Notifications and Reconciliation need to consume. The payment operation must remain successful even if an SMS or email provider is unavailable. Callback and settlement events may be delivered more than once, so consumers must be idempotent. Phase 2 requires Notifications and Reconciliation to evolve through a message broker or an equivalent service split.

## Options considered

### Option A – Direct synchronous service calls

Payment Processing calls Notification Service and Reconciliation code directly.

- **Advantages:** Simple to implement; fewer runtime components; easy local debugging.
- **Trade-offs:** Tight coupling; provider outages can increase payment latency; changes to notification behavior affect payment orchestration; limited independent scaling.

### Option B – Event-driven communication through a message broker

Payment Processing publishes payment outcome events; callback and settlement ingestion publish their own events; independent consumers handle notifications and reconciliation.

- **Advantages:** Loose coupling; independent consumers; durable buffering/retries when supported by the broker; easier extension to new notification channels and billers.
- **Trade-offs:** More deployment/configuration complexity; eventual consistency; duplicate delivery and ordering need explicit handling; broker monitoring and dead-letter policies are required.

### Option C – In-process Observer/Event Bus as a transitional equivalent

The application publishes named events to local subscribers. The current `AsyncEventBus` is an implementation of this option for tests and local development.

- **Advantages:** Small dependency footprint; simple deterministic tests; supports separation of publisher and consumer logic.
- **Trade-offs:** Not durable across process restarts; not independently scalable; not sufficient by itself as the final broker-backed Phase 2 deployment unless the team documents an equivalent service split.

## Proposed decision

Use the in-process Observer bus for local development and unit/integration testing, while keeping event contracts independent of the bus implementation. For final Phase 2 deployment, prefer a broker (for example RabbitMQ) selected with the DevOps owner. If the team chooses an equivalent service split instead, document its durability, retry, and failure semantics.

## Event contracts

- `payment.completed`
- `payment.failed`
- `payment.unknown`
- `topupnet.callback.received`
- `reconciliation.report.created`
- `reconciliation.mismatch.detected`

All events should carry a stable event ID, event type, occurred-at timestamp, and canonical PayLink payment reference where applicable. The current callback record uses a unique `(biller_name, callback_id)` key; notification consumers should also deduplicate using event/notification IDs.

## Data ownership

- Payment Processing owns payment state transitions and requests wallet hold finalization/release.
- Biller Integration owns provider protocol translation and callback receipt/deduplication.
- Notifications owns notification records, providers, and delivery retry state.
- Reconciliation owns settlement file parsing, matching, report/discrepancy records, and resolution candidates. Payment Processing applies any payment/wallet resolution.

## Consequences and follow-up

1. Ahmed must select/configure the final broker or document the chosen equivalent split.
2. Payment Processing must publish the named payment outcome events and consume `topupnet.callback.received`.
3. Reconciliation must publish report/mismatch events once the reporting flow is integrated.
4. Consumers must be idempotent; provider failures must not undo payment outcomes.
5. Broker retry/backoff, dead-letter, message retention, and local Docker Compose wiring remain to be completed with Ahmed.
