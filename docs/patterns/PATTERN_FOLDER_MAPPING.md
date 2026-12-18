# Design Pattern to Repository Folder Mapping

This mapping reflects the patterns implemented in the current PayLink Phase 2 codebase.

A pattern is marked as implemented only when its corresponding implementation exists in the repository. Detailed problem, code-before illustration, prompt/answer summary, critique and final-code notes are in [PATTERN_CATALOG.md](PATTERN_CATALOG.md).

| Pattern | Project use | Current folder / files | Owner in Phase 2 plan | Status |
|---|---|---|---|---|
| Adapter | Translate each biller's protocol into the common biller contract | `app/integrations/base_adapter.py`, `app/integrations/*_adapter.py` | Mohamed | Implemented |
| Factory | Create and select configured biller adapters | `app/integrations/biller_factory.py`, `app/integrations/container.py`, `config/billers.json` | Mohamed | Implemented |
| Strategy – Fee Calculation | Select fixed, percentage-based, or tiered fee calculation rules | `app/fees/service.py` (`FeeStrategy`, `FixedFeeStrategy`, `PercentageFeeStrategy`, `TieredFeeStrategy`, `FEE_STRATEGIES`) | Rawan | Implemented |
| Strategy – Commission | Calculate agent commissions using a configurable commission strategy | `app/payments/commission.py` (`CommissionStrategy`, `PercentageCommissionStrategy`) | Rawan | Implemented |
| State Machine | Define and validate allowed Payment lifecycle transitions | `app/payments/status.py` (`PaymentStatus`, `ALLOWED_TRANSITIONS`, `can_transition`) | Rawan | Implemented as a table-driven state machine |
| Chain of Responsibility | Execute customer validation, velocity, and daily-limit fraud checks in sequence | `app/payments/fraud.py` (`FraudCheck`, `CustomerValidationCheck`, `VelocityCheck`, `DailyLimitCheck`, `build_fraud_chain`) | Rawan | Implemented |
| Observer | React to payment outcome events and dispatch notifications | `app/events/bus.py`, `app/notifications/observer.py`, `app/notifications/bootstrap.py` | Ahmed + Rawan | Implemented as an in-process observer; durable broker deployment remains a team task |
| Command | Encapsulate biller status-query and retry operations | `app/notifications/commands.py`, `app/integrations/retry_commands.py` | Mohamed + Rawan | Implemented; retry worker integration is available in the payment processing flow |

## Implementation Notes

### Fee Strategy

The fee calculation module uses a common `FeeStrategy` interface with separate implementations:

- `FixedFeeStrategy`: Electricity and water fees.
- `PercentageFeeStrategy`: Mobile fees with a minimum fee.
- `TieredFeeStrategy`: Internet fees based on payment amount.

`FEE_STRATEGIES` maps each supported service type to its corresponding strategy.

Promotional pricing is handled separately through the existing `BillerPromotion` validation and active-promotion logic.

### Commission Strategy

`PercentageCommissionStrategy` calculates agent commission as 40% of the service fee.

Commission crediting is restricted to completed payments and uses a payment-specific ledger reference to prevent duplicate credits.

### Payment State Machine

`PaymentStatus` defines the payment states, while `ALLOWED_TRANSITIONS` defines permitted transitions.

`can_transition()` validates transitions before they are applied.

This is a table-driven state machine implementation, not a GoF State pattern implementation using separate state classes.

### Fraud Chain

The fraud checks are executed in the following order:

1. Customer validation.
2. Velocity check.
3. Daily payment limit check.

Each check is responsible for its own validation rule and passes control to the next check when successful.

### Observer and Command

The Observer implementation dispatches payment outcome events to notification handlers.

The Command implementation encapsulates biller operations such as status queries and retry-related commands.

## Pattern Documentation Files

- Adapter and Factory: `docs/patterns/ADAPTER_FACTORY.md`
- Observer and Command: `docs/patterns/OBSERVER_COMMAND.md`
- Pattern-to-folder mapping: `docs/patterns/PATTERN_FOLDER_MAPPING.md`

The repository contains six implemented, countable pattern implementations across the team: Adapter, Factory, Strategy, Chain of Responsibility, Observer and Command. The payment lifecycle is additionally guarded by a table-driven state machine; it is documented but is not counted as a classical GoF State pattern because it does not use separate state classes.
