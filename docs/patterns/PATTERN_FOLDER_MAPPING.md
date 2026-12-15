# Design Pattern to Repository Folder Mapping

This mapping is for team review. A folder is listed as implemented only when the corresponding code is present in this repository snapshot.

| Pattern | Project use | Current folder / files | Owner in Phase 2 plan | Status in this snapshot |
|---|---|---|---|---|
| Adapter | Translate each biller's protocol to the common contract | `app/integrations/base_adapter.py`, `app/integrations/*_adapter.py` | Mohamed | Implemented |
| Factory | Create/select configured biller adapters | `app/integrations/biller_factory.py`, `app/integrations/container.py`, `config/billers.json` | Mohamed | Implemented |
| Strategy | Select fixed, percentage, tiered and promotional fee rules | Expected under `app/fees/` | Rawan | Not evidenced as a Strategy class in this snapshot; current `app/fees/service.py` uses conditional logic |
| State | Restrict Payment lifecycle transitions | Expected under Payment Processing package (not present in this snapshot) | Rawan | Not evidenced in this snapshot |
| Chain of Responsibility | Run daily-limit, velocity and blocked-account fraud rules | Expected under Fraud Checks package (not present in this snapshot) | Rawan | Not evidenced in this snapshot |
| Observer | React to payment outcome events and dispatch notifications | `app/events/bus.py`, `app/notifications/observer.py`, `app/notifications/bootstrap.py` | Ahmed + Mohamed | Implemented as an in-process observer; durable broker remains a team deployment task |
| Command | Encapsulate retry/status-query operations | `app/notifications/commands.py`, `app/integrations/retry_commands.py` | Mohamed | Implemented; scheduler/worker invocation remains an integration task |

## Pattern documentation files

- Adapter and Factory: `docs/patterns/ADAPTER_FACTORY.md`
- Observer and Command: `docs/patterns/OBSERVER_COMMAND.md`
- This mapping: `docs/patterns/PATTERN_FOLDER_MAPPING.md`

The assignment requires at least five patterns across the team. Mohamed's current snapshot documents Adapter, Factory, Observer and Command. Rawan must supply evidence and documentation for the required fee, payment-state and fraud patterns before the team claims the full five-pattern requirement is complete.
