# Mohamed – Phase 2 Prompt and Engineering Decision Log

Updated: 2026-12-20

The summaries below capture task requests and implementation decisions; they are not
verbatim chat transcripts. No missing prompts, tool runs or approvals are reconstructed.

| Date | Author | Stage | Tool | Prompt / request summary | AI output summary | Verdict and critique |
|---|---|---|---|---|---|---|
| 2026-12-14 | Mohamed | Integration design | ChatGPT | Implement the shared biller adapter contract and extensible factory using the existing Phase 1 diagram. | Added async adapter interface, registry/factory and tests. | **Fixed:** kept the factory as a registry with dependency injection instead of adding hard-coded provider branches. |
| 2026-12-14 | Mohamed | Biller integration | ChatGPT | Implement ElectroCo, AquaCo and TopUpNet adapters and local mock servers without inventing undocumented production details. | Added REST/JSON, SOAP-style XML and asynchronous REST adapter examples. | **Fixed:** endpoint paths and payload fields were labelled as provisional mock contracts because the brief does not specify full provider schemas. |
| 2026-12-14 | Mohamed | Resilience | ChatGPT | Handle 10-second biller timeouts and retry Unknown payments safely. | Proposed timeout mapping and retry behavior. | **Rejected:** retrying the payment POST after timeout was unsafe because the biller may already have received it. Use status queries/reconciliation rather than blindly resubmitting the charge. |
| 2026-12-14 | Mohamed | Notifications | ChatGPT | Implement SMS/Push notification handling and failed-delivery retries. | Added observer, providers, templates and retry command. | **Fixed:** Push was not given the SMS/Email retry policy because team decision A-16 explicitly treats Push separately. Provider failure does not change Payment state. |
| 2026-12-14 | Mohamed | Reconciliation | ChatGPT | Reconcile settlement entries against PayLink payments and report discrepancies. | Added exact-decimal CSV parser, matching report and resolution candidates. | **Rejected:** silently overwriting a PayLink Failed payment when the biller says Success was unsafe and contradicted US-26 AC-2. The discrepancy is flagged for support review. |
| 2026-12-14 | Mohamed | ElectroCo v2 | ChatGPT | Isolate API v2 field renaming, piaster conversion and request signing within ElectroCo integration. | Added a configurable v2 adapter and signed mock contract. | **Fixed:** because exact v2 field names and signature rules are absent from the brief, defaults are documented as provisional pending the official contract. |
| 2026-12-20 | Mohamed | Notification reliability | ChatGPT | Start the notification retry worker with the API lifecycle, use the retry command, and make the SMS outage reproducible with `MOCK_SMS_FAIL=1`. | Added an application-managed worker, five-second polling, command-based retries, a forced-failure mock provider option, and a worker test for initial send plus three failed retries ending in `Undelivered`. | **Implemented and tested:** the worker is cancelled on application shutdown. The provider remains a mock; no real SMS vendor is connected. |
| 2026-12-20 | Mohamed | Reconciliation correctness | ChatGPT | Correct false status mismatches, ignore payments not yet sent to the biller, and apply an approved outcome to an `Unknown` payment. | Normalized equivalent `Refunded`/`Failed` final outcomes, excluded `Initiated`/`FundsHeld`/`Rejected` from missing-settlement counts, and added a confirmed resolution endpoint that delegates financial processing to Payment Processing. | **Implemented with ownership boundary:** the existing Payment Processing recovery handler performs the payment/wallet transition. The endpoint still needs team authorization/review before production use. |
| 2026-12-20 | Mohamed | Adapter contract | ChatGPT | Standardize adapter validation exceptions and align ElectroCo v2 status/response fields with v1. | Added `BillerValidationError`; v2 trims status, recognizes `paid`, and returns normalized amount/error/message fields. | **Implemented at integration boundary; team dependency remains:** the current Payment Service catches the shared base `BillerIntegrationError`, so it would currently classify this subtype as `Unknown`. Rawan must catch `BillerValidationError` first and map it to a client-validation response. Mohamed did not edit her Payment Service file. |
| 2026-12-20 | Mohamed | Mock and integration evidence | ChatGPT | Complete AquaCo delay, ElectroCo v2 failure/delay, automatic TopUpNet callback and missing cross-module test cases. | Added configurable mock behaviors and tests for AquaCo failure/refund/SMS, timeout/Unknown customer notification, automatic callback, new-biller payment and duplicate settlement upload. | **Implemented locally:** mock contracts are provisional; Docker Compose and real broker deployment were not run in this verification. |
| 2026-12-20 | Mohamed | Documentation and Git handoff | ChatGPT | Remove draft wording, document actual changes, correct ADR delivery claims and verify the TDD history without rewriting authors. | Updated implementation notes, test counts and current Git-ref description; clarified that broker retry/DLQ/publisher-confirm/ACK-after-persist guarantees are not implemented. | **Fixed:** existing commit authors and historical commits were preserved. The TDD ref still requires team PR review and merge. |

## Review notes

- Exact provider payloads, URLs and signing conventions remain provisional where the
  assignment does not provide an official contract.
- Payment Service handling of `BillerValidationError` and the financial resolution workflow
  require review with Rawan; Reconciliation must not independently duplicate Wallet logic.
- ADR-003 documents the RabbitMQ code that exists and explicitly lists missing delivery
  guarantees.
- Git author metadata was not rewritten.
