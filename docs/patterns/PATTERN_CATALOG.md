# PayLink Phase 2 – Design Pattern Catalogue

This catalogue documents patterns present in the current repository. The code-before
examples are **illustrative anti-patterns**, written to explain the problem; they are not
claimed to be copied from a historical commit. Prompts in this catalogue are accurate
prompts prepared for the documented design, but are not represented as verbatim copies
of earlier chat sessions. For the actual AI-use evidence, see `docs/prompt-log.md`.

The team has more than the required five patterns. Mohamed's main ownership is Adapter,
Factory, Observer/Notifications and Command for retry operations. Strategy and Chain of
Responsibility are owned by Rawan. The payment state transition table is documented
separately and is not counted as a classical GoF State implementation.

---

## 1. Adapter – Biller Integration (Mohamed)

**Problem.** ElectroCo uses REST/JSON, AquaCo uses SOAP-style XML, and TopUpNet uses
REST/JSON with a later callback. Payment Processing should not need to know those protocol
differences or provider-specific error codes.

**Code before – illustrative anti-pattern.** A payment service can become coupled to all
provider payloads:

```python
if biller_name == "ElectroCo":
    response = await client.post(url, json={"meter": meter_id, "amount": str(amount)})
elif biller_name == "AquaCo":
    response = await client.post(url, content=build_soap_xml(meter_id, amount))
else:
    response = await client.post(
        url, json={"subscriber": meter_id, "value": str(amount)}
    )
# Each branch then parses different status and error fields.
```

**AI refactoring prompt.** "Design an asynchronous BillerAdapter contract for inquiry,
payment and status query. Implement one adapter per biller protocol. Normalize results
and exceptions, retain Decimal money handling, distinguish timeouts from confirmed
failures, and keep provider-specific request/response details outside Payment Processing.
Do not invent a production API contract when only a mock contract is supplied."

**AI answer summary.** Use an abstract `BillerAdapter` contract and concrete
`ElectroCoAdapter`, `AquaCoAdapter`, `TopUpNetAdapter` and `ElectroCoV2Adapter`
implementations. Each adapter translates its protocol into PayLink's normalized result.

**Critique and corrections.** A generic retry of a payment POST after a timeout is unsafe
because the biller may already have processed the first request. The implementation raises
`BillerTimeoutError` and leaves the Payment owner to query status; the timeout is not
reported as a confirmed failure. Mock endpoints and payload names remain labelled as
provisional where the official brief does not specify them.

**Final code.** `app/integrations/base_adapter.py`, `http.py`, `electroco_adapter.py`,
`aquaco_adapter.py`, `topupnet_adapter.py`, `electroco_v2_adapter.py`.

**Tests.** `tests/unit/integrations/test_biller_adapters.py`,
`tests/unit/integrations/test_electroco_v2.py` and mock/integration tests.

---

## 2. Factory / Registry – Adapter Selection (Mohamed)

**Problem.** Callers need the configured adapter for a biller without constructing
provider implementations or changing Payment Processing whenever a new biller is added.

**Code before – illustrative anti-pattern.** A central selector hard-codes each provider:

```python
def get_adapter(name):
    if name == "ElectroCo":
        return ElectroCoAdapter(...)
    if name == "AquaCo":
        return AquaCoAdapter(...)
    if name == "TopUpNet":
        return TopUpNetAdapter(...)
    raise ValueError("Unknown biller")
```

**AI refactoring prompt.** "Implement an extensible registry/factory for BillerAdapter
instances with dependency injection, normalized names and a clear unsupported-biller
error. New adapter registration must not require editing the factory selection logic.
Load adapter configuration in a composition root and test adding a separate new adapter."

**AI answer summary.** `BillerFactory` stores registered adapters under normalized biller
names; `container.py` wires implementations from configuration and environment variables.

**Critique and corrections.** Unknown billers must fail explicitly rather than silently
falling back to a default adapter. The Factory returns registered instances; per-request
construction can be added later only if the team needs it. The new-biller test verifies
that a separate adapter module and configuration entry do not require modifying the
Factory selection logic.

**Final code.** `app/integrations/biller_factory.py`, `app/integrations/container.py`,
`config/billers.json`.

**Tests.** `tests/unit/test_biller_factory.py`,
`tests/unit/integrations/test_factory_container.py`,
`tests/unit/integrations/test_new_biller_extensibility.py`.

---

## 3. Strategy – Fee Calculation (Rawan)

**Problem.** Electricity/water fees are fixed, mobile fees are percentage-based with a
minimum, and internet fees are tiered. A single large conditional couples fee selection
to calculation details.

**Code before – illustrative anti-pattern.**

```python
def fee_for(service_type, amount):
    if service_type == "electricity" or service_type == "water":
        return Decimal("2.50")
    if service_type == "mobile":
        return max(amount * Decimal("0.015"), Decimal("1.00"))
    if service_type == "internet":
        return Decimal("2.00") if amount <= 200 else Decimal("4.00")
```

**AI refactoring prompt.** "Refactor PayLink fee calculation into a Strategy interface
with fixed, percentage and tiered implementations. Keep exact Decimal calculations,
retain the configured service rules, and keep promotional validation separate from the
calculation strategy."

**AI answer summary.** A `FeeStrategy` interface defines `calculate`; concrete strategy
classes implement fixed, percentage-with-minimum and tiered rules, selected through
`FEE_STRATEGIES`.

**Critique and corrections.** The implementation must preserve the actual configured
fees and use `Decimal`, not binary floating point. Promotional pricing remains a separate
validation/override step instead of contaminating each strategy.

**Final code.** `app/fees/service.py` (`FeeStrategy`, `FixedFeeStrategy`,
`PercentageFeeStrategy`, `TieredFeeStrategy`, `FEE_STRATEGIES`).

**Tests.** `tests/test_fees.py` and `tests/unit` fee-related tests.

---

## 4. Chain of Responsibility – Fraud Checks (Rawan)

**Problem.** Payment validation, velocity protection and daily-limit checks are separate
rules. Combining them in one long function makes the order hard to extend and test.

**Code before – illustrative anti-pattern.**

```python
def validate_payment(context):
    validate_customer(context)
    check_velocity(context)
    check_daily_limit(context)
```

**AI refactoring prompt.** "Implement a Chain of Responsibility for customer
validation, velocity checks and daily payment limits. Each handler should validate its
own rule and pass the context to the next handler only on success. Preserve current
business limits and make each handler unit-testable."

**AI answer summary.** `FraudCheck` supplies `set_next` and `handle`; concrete handlers
validate the customer, velocity and daily limit. `build_fraud_chain` assembles the order.

**Critique and corrections.** The chain must use the existing 5,000 EGP Basic and
30,000 EGP Verified daily limits, a 60-second velocity window and the existing block
behavior. It must not silently change the business rules while refactoring.

**Final code.** `app/payments/fraud.py` (`FraudCheck`,
`CustomerValidationCheck`, `VelocityCheck`, `DailyLimitCheck`, `build_fraud_chain`).

**Tests.** `tests/test_fraud.py`.

---

## 5. Observer – Payment Events to Notifications (Ahmed + Mohamed, with Rawan's publisher)

**Problem.** Payment Processing needs to notify customers, but the payment result must
not depend on SMS, Push or Email provider availability.

**Code before – illustrative anti-pattern.**

```python
# Inside payment processing:
await sms_provider.send(customer.phone, message)
await push_provider.send(customer.push_token, message)
```

**AI refactoring prompt.** "Implement an Observer-style event publisher/subscriber so
payment outcome events can be handled by a separate Notifications module. Provider
failures must not reverse payment outcomes. Keep event payloads explicit, isolate the
subscriber, and make duplicate event delivery safe."

**AI answer summary.** `AsyncEventBus` publishes named events; `NotificationObserver`
subscribes to completed, failed and unknown payment events and delegates delivery to
`NotificationService`.

**Critique and corrections.** A provider error must not be allowed to escape into the
payment outcome. The current in-process bus is a development/test implementation, not a
durable broker. Notification records now have a unique event/channel key so redelivery
of the same payment event does not create or send a duplicate notification. The team must
still connect the final broker or approved service split in Docker Compose.

**Final code.** `app/events/bus.py`, `app/notifications/observer.py`,
`app/notifications/service.py`, `app/notifications/bootstrap.py`,
`app/models/notifications.py`.

**Tests.** `tests/unit/notifications/` and
`tests/integration/test_payment_notifications.py`.

---

## 6. Command – Retry Operations (Mohamed)

**Problem.** Retrying a notification and querying an Unknown biller payment are
operations that need to be invoked independently by a scheduler/worker and tested
without embedding their behavior in the scheduler.

**Code before – illustrative anti-pattern.**

```python
# A worker directly knows all retry details and provider calls.
await notification_service.retry_notification(notification_id)
await adapter.query_status(payment_reference)
```

**AI refactoring prompt.** "Apply the Command Pattern to notification retry and biller
status-query operations. Each command should encapsulate one operation and expose
`execute()`. The biller command must query status only; it must never resubmit a payment
when resolving an Unknown outcome."

**AI answer summary.** `RetryNotificationCommand` encapsulates one notification retry;
`QueryBillerStatusCommand` encapsulates one read-only biller status query.

**Critique and corrections.** Re-submitting a payment is not an acceptable status retry
because it can double-charge the customer. The biller command only calls `query_status`.
SMS/Email retry policy is kept separate from Push because the project/team rule does not
assign Push the same retry behavior.

**Final code.** `app/notifications/commands.py`,
`app/integrations/retry_commands.py`, `app/notifications/service.py`.

**Tests.** `tests/unit/notifications/test_notifications.py`,
`tests/unit/integrations/test_retry_commands.py`.

---

## Payment lifecycle note – Table-driven state machine (Rawan)

`app/payments/status.py` defines `PaymentStatus`, `ALLOWED_TRANSITIONS` and
`can_transition`. This is an explicit table-driven state machine used to guard lifecycle
transitions. It is **not** implemented as a set of separate GoF State classes, so this
catalogue does not count it as a separate classical State Pattern implementation.
