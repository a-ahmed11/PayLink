# Mohamed – Phase 2 Prompt Log (Draft for Team Review)

> Keep this log honest. These entries summarize prompts and review decisions used while implementing Mohamed's assigned modules. Confirm the tool/model and dates against the actual team workflow before final submission.

| Date | Author | Stage | Tool | Prompt / request summary | AI output summary | Verdict and critique |
|---|---|---|---|---|---|---|
| 2026-12-14 | Mohamed | Integration design | ChatGPT | Implement the shared biller adapter contract and extensible factory using the existing Phase 1 diagram. | Added async adapter interface, registry/factory and tests. | **Fixed:** kept the factory as a registry with dependency injection instead of adding hard-coded provider branches. |
| 2026-12-14 | Mohamed | Biller integration | ChatGPT | Implement ElectroCo, AquaCo and TopUpNet adapters and local mock servers without inventing undocumented production details. | Added REST/JSON, SOAP-style XML and asynchronous REST adapter examples. | **Fixed:** endpoint paths and payload fields were labelled as provisional mock contracts because the brief does not specify full provider schemas. |
| 2026-12-14 | Mohamed | Resilience | ChatGPT | Handle 10-second biller timeouts and retry Unknown payments safely. | Proposed timeout mapping and retry behavior. | **Rejected:** retrying the payment POST after timeout was unsafe because the biller may already have received it. Use status queries after 1/5/15 minutes instead. |
| 2026-12-14 | Mohamed | Notifications | ChatGPT | Implement SMS/Push notification handling and failed-delivery retries. | Added observer, providers, templates and retry command. | **Fixed:** Push was not given the SMS/Email retry policy because team decision A-16 explicitly treats Push separately. Provider failure does not change Payment state. |
| 2026-12-14 | Mohamed | Reconciliation | ChatGPT | Reconcile settlement entries against PayLink payments and report discrepancies. | Added exact-decimal CSV parser, matching report and resolution candidates. | **Rejected:** silently overwriting a PayLink Failed payment when the biller says Success was unsafe and contradicted US-26 AC-2. The discrepancy is flagged for support review. |
| 2026-12-14 | Mohamed | ElectroCo v2 | ChatGPT | Isolate API v2 field renaming, piaster conversion and request signing within ElectroCo integration. | Added a configurable v2 adapter and signed mock contract. | **Fixed:** because exact v2 field names and signature rules are absent from the brief, defaults are documented as provisional and configurable pending the official contract. |

## Required follow-up

- Replace generic tool/model labels with the exact tool/model used if required by the course.
- Attach screenshots/commit references only when they exist.
- Add the team's approved mock contract details once supplied.
