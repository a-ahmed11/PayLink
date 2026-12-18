
# PayLink - AI Prompt Log

This document records the AI tools used during Phase 1,
the prompts submitted, generated outputs, and human modifications.

## Prompt Log

### Entry 1: GitHub Actions Workflow

- **Date:** 2026-11-25
- **Task:** Create CI Workflow
- **AI Tool:** ChatGPT
- **Purpose:** Generate a GitHub Actions workflow for the PayLink backend.

**Prompt:**

"Create a GitHub Actions CI workflow for a Python FastAPI
project using MySQL. The workflow should install dependencies,
check Python syntax, run a linter, and execute tests."

**AI Output:**

Generated a GitHub Actions YAML workflow using Python,
pip, Ruff, and Pytest.

**Human Review / Modifications:**

Reviewed the generated workflow and added it to
.github/workflows/ci.yml.

**Result:**

The workflow successfully installed dependencies,
checked Python syntax, and ran the linter.
The test step failed because no tests existed yet.

---

### Entry 2: user stories

- **Date:** 2026-11-23
- **Task:** Create 13 user stories and stalkholders
- **AI Tool:** chatgpt
- **Purpose:** generate 13 user stories

**Prompt:**

# PayLink – Requirements Analysis Prompt

**Role:**  
Act as an experienced Software Requirements Analyst specializing in Software Engineering.

**Context:**  
I am working on a university project called **PayLink**, a digital wallet and bill-payment backend system in Egypt, similar to Fawry and Vodafone Cash.

Use the attached **PayLink Year Work Project – Student Brief** as your primary source. It contains the project description, business rules, functional requirements, and system constraints.

**Tasks:**

1. **Problem Summary:** Write one concise paragraph explaining PayLink's purpose, the problems it solves, and its expected benefits, focusing on reliable payments, wallet management, duplicate-charge prevention, and biller integration.

2. **Stakeholders:** Identify and briefly describe the responsibilities of Customer, Agent, System Administrator, Support Employee, Billers, PayLink Management, and Engineering Team.

3. **User Stories:** Convert exactly the first 13 functional requirements (FR-1 to FR-13) into 13 User Stories (US-01 to US-13), using:
   "As a [role], I want [feature], so that [benefit]."
   
   Include each story's ID, corresponding FR ID, title, description, and priority (Must, Should, or Could). Preserve the original meaning and priorities.

4. **Acceptance Criteria:** Provide clear, specific, testable criteria for every User Story using Given / When / Then. Include successful and important failure scenarios where applicable, following the document's business rules, payment states, and constraints.

5. **Requirements Review:** Identify unclear, incomplete, conflicting, or ambiguous requirements, along with assumptions and decisions requiring clarification.

**Constraints:**
- Use the attached Student Brief as the primary source.
- Preserve all original business rules, terminology, and numerical values.
- Do not invent features or change requirements.
- Keep the language simple, professional, and suitable for undergraduate Software Engineering students.
- Ensure consistency, completeness, clarity, and testability across all User Stories and Acceptance Criteria.
- Clearly identify information not specified in the source instead of making assumptions.

**Expected Output:**

1. Problem Summary (one paragraph).
2. Stakeholders (table: Stakeholder | Responsibilities).
3. Exactly 13 User Stories (US-01 to US-13), each containing:
   - User Story ID
   - Functional Requirement ID
   - Title
   - Description
   - Priority
   - Acceptance Criteria (Given / When / Then)
4. Requirements Review (ambiguities, missing information, assumptions, and clarification decisions).

**AI Output:**

Generated a requirements analysis containing:

Problem Summary.

Stakeholder identification and responsibilities.

13 User Stories (US-01 to US-13) linked to FR-1 to FR-13.

Acceptance Criteria using Given / When / Then.

Priority classification (Must, Should, Could).

Requirements review, including ambiguities and missing information.

**Human Review / Modifications:**

Reviewed the generated User Stories and Acceptance Criteria against the official PayLink Student Brief to ensure they preserve the original business rules, functional requirements, priorities, and numerical values. Any assumptions or unclear requirements were identified for further discussion with the team.

**Result:**

Produced a structured requirements analysis document covering the first 13 functional requirements. The output provides a clear foundation for reviewing and finalizing the User Stories before proceeding with the system design phase.

### Entry 3: Understanding Dockerfile and Docker Compose

- **Date:** 2026-11-24
- **Task:** Understanding Dockerfile and Docker Compose
- **AI Tool:** ChatGPT
- **Purpose:** o understand how Dockerfile and Docker Compose work, why they are needed, and how to implement them independently in the PayLink project.

**Prompt:**

Explain Dockerfile and Docker Compose step by step in a beginner-friendly way. Clarify the purpose of each file, explain their commands and configuration, and guide me through creating them for the PayLink project using Python and FastAPI.

**AI Output:**

Provided a step-by-step explanation of Dockerfile and Docker Compose, including their purpose, main components, and how they can be used in the PayLink project.

**Human Review / Modifications:**

Reviewed the explanation to understand the Docker concepts and how each configuration works before implementing them in the project.

**Result:**

Gained a better understanding of Dockerfile and Docker Compose and became more prepared to create and configure them independently for the PayLink project.


### Entry 4: UML Diagrams Generation

- **Date:** 2026-11-24
- **Task:** Generate UML Diagrams
- **AI Tool:** ChatGPT
- **Purpose:**  Generate the Domain Class Diagram, Use Case Diagram, and Sequence Diagram for the Pay a Bill process based on the project requirements.

**Prompt:**

"Generate the Domain Class Diagram, Use Case Diagram, and Sequence Diagram for the Pay a Bill process based on the PayLink project requirements."

**AI Output:**

Generated all three requested UML diagrams:

Domain Class Diagram.

Use Case Diagram.

Sequence Diagram for Pay a Bill.

The generated diagrams were reviewed to ensure they matched the project requirements.

**Human Review / Modifications:**

Reviewed the generated diagrams and identified an extra actor in the Use Case Diagram that was not required. Removed the unnecessary actor to make the diagram consistent with the project requirements.
**Result:**

[Final result]

Obtained the three UML diagrams. The Use Case Diagram was corrected after removing the extra actor, and the diagrams were prepared for further review and use in the project documentation.

### Entry 5: Completing the Remaining User Stories

- **Date:**  2026-11-23
- **Task:** Generating the Remaining User Stories
- **AI Tool:** ChatGPT
- **Purpose:** To complete the remaining User Stories based on the project requirements while maintaining consistency with the first 13 User Stories.

**Prompt:**

Continue generating the remaining User Stories based on the provided project requirements. Follow the same structure, writing style, and level of detail used in the first 13 User Stories. Include clear Acceptance Criteria using the Given/When/Then format and assign an appropriate priority (Must, Should, or Could) to each User Story. Ensure that all requirements are covered without duplication or adding unsupported features.

**AI Output:**

Generated the remaining User Stories following the structure and format of the first 13 User Stories, including Acceptance Criteria and priorities.

**Human Review / Modifications:**

Reviewed the generated User Stories to ensure they were consistent with the original requirements, properly structured, and did not duplicate existing User Stories.

**Result:**

Completed the remaining User Stories and maintained a consistent structure across the project's requirements documentation

## Phase 2 – Mohamed's Integration, Notifications and Reconciliation Work

> The six entries below are concise summaries carried over from `docs/mohamed-phase2-prompt-log.md`; they are not verbatim prompt transcripts. The model label is normalized to ChatGPT (GPT-6). Verdicts record the engineering review made against the code and project constraints in this revision.

| Date | Author | Stage | Tool and model | Prompt / request summary | AI answer summary | Verdict (accepted, fixed or rejected) and critique |
|---|---|---|---|---|---|---|
| 2026-12-14 | Mohamed | Integration design | ChatGPT (GPT-6) | Implement a shared biller adapter contract and an extensible factory based on the existing project design. | Added an async adapter interface, registry/factory and tests. | **Fixed:** kept the factory as a registry with dependency injection instead of hard-coded provider branches. |
| 2026-12-14 | Mohamed | Biller integration | ChatGPT (GPT-6) | Implement ElectroCo, AquaCo and TopUpNet adapters and local mock servers without inventing undocumented production details. | Added REST/JSON, SOAP-style XML and asynchronous REST adapter examples. | **Fixed:** endpoint paths and payload fields were labelled as provisional mock contracts because the brief does not specify complete provider schemas. |
| 2026-12-14 | Mohamed | Resilience | ChatGPT (GPT-6) | Handle 10-second biller timeouts and safely retry payments that become Unknown. | Proposed timeout mapping and retry behavior. | **Rejected:** retrying the payment POST after timeout could duplicate a charge. Status queries are used for Unknown payments instead. |
| 2026-12-14 | Mohamed | Notifications | ChatGPT (GPT-6) | Implement SMS/Push notification handling and failed-delivery retries. | Added observer, providers, templates and retry command. | **Fixed:** Push was not automatically given the SMS/Email retry policy; provider failure is kept separate from payment outcome. |
| 2026-12-14 | Mohamed | Reconciliation | ChatGPT (GPT-6) | Reconcile settlement entries against PayLink payments and report discrepancies. | Added exact-decimal CSV parsing, matching report and resolution candidates. | **Rejected:** silently overwriting a PayLink Failed payment when the biller says Success is unsafe; the mismatch is flagged for review. |
| 2026-12-14 | Mohamed | ElectroCo v2 | ChatGPT (GPT-6) | Isolate API v2 field changes, piaster conversion and request signing inside ElectroCo integration. | Added a configurable v2 adapter and signed mock contract. | **Fixed:** exact v2 field names and signature rules are absent from the brief, so the local defaults are documented as provisional pending confirmation. |

### Phase 2 prompt-log review notes

- The six earlier Phase 2 prompts are retained as summaries because verbatim prompt transcripts were not present in the source files.
- Dates are retained from the project log; the model is recorded as ChatGPT (GPT-6).
- The review decisions below distinguish accepted implementation details from AI suggestions that were rejected or corrected for payment safety, idempotency, service ownership, or missing external provider specifications.

### Entry 7: Make Notification Event Consumption Idempotent

- **Date:** 2026-12-18
- **Author:** Mohamed — AI-assisted implementation record
- **Stage:** Notifications resilience
- **Tool and model:** ChatGPT (GPT-6)
- **Request summary:** Review duplicate delivery risk in the payment outcome observer and ensure a repeated event does not create or send duplicate channel notifications.
- **AI output summary:** Added a stable SHA-256 event key, a unique database index per event/channel, and duplicate handling including the concurrent unique-constraint race.
- **Engineering review (GPT-6, this revision):** **Fixed.** A pre-insert lookup alone is not sufficient under concurrent consumers, so a unique database constraint and recovery read were added. A real broker still needs to preserve the same event ID when redelivering a message.
- **Evidence:** `tests/unit/notifications/test_notifications.py::test_duplicate_payment_event_does_not_send_duplicate_notifications`.

### Entry 8: Publish Reconciliation Events After Report Persistence

- **Date:** 2026-12-18
- **Author:** Mohamed — AI-assisted implementation record
- **Stage:** Reconciliation / event-driven integration
- **Tool and model:** ChatGPT (GPT-6)
- **Request summary:** Complete the event-driven boundary for settlement reporting without moving Payment state or wallet ownership into Reconciliation.
- **AI output summary:** The route now publishes `reconciliation.report.created` after the report commit and `reconciliation.mismatch.detected` when discrepancies exist; both carry stable report-based event IDs.
- **Engineering review (GPT-6, this revision):** **Rejected and corrected.** Automatically changing a Failed payment because the settlement says Success would violate ownership and could cause an incorrect financial result. The event only flags the discrepancy for review; Payment Processing remains responsible for approved state/ledger resolution.
- **Evidence:** `tests/integration/test_callbacks_and_reconciliation_routes.py::test_reconciliation_publishes_persisted_report_and_mismatch_events`.

### Entry 9: Add a Stable TopUpNet Callback Event Envelope

- **Date:** 2026-12-18
- **Author:** Mohamed — AI-assisted implementation record
- **Stage:** Biller callbacks / event contract
- **Tool and model:** ChatGPT (GPT-6)
- **Request summary:** Make the TopUpNet callback event carry a stable identity and timestamp for downstream idempotent consumers.
- **AI output summary:** Added `event_id=topupnet:{callback_id}` and a UTC `occurred_at` value to the single event published for an accepted callback.
- **Engineering review (GPT-6, this revision):** **Fixed.** The event ID is derived from the persisted callback ID rather than a random value, so a duplicate callback has a stable identity; the existing duplicate-receipt guard still prevents republishing it.
- **Evidence:** `tests/integration/test_callbacks_and_reconciliation_routes.py::test_duplicate_topupnet_callback_publishes_payment_event_only_once`.

### Reviewed AI suggestions — rejected or corrected

| AI suggestion | Review outcome | Reason / final treatment |
|---|---|---|
| Replace the biller factory with fixed provider-specific branches. | **Fixed** | Keep a registry and dependency-injected adapters so a new biller does not require edits to existing provider branches. |
| Treat guessed provider payload fields and endpoint paths as official contracts. | **Rejected / corrected** | Keep sample schemas labelled as local mock contracts until the instructor or provider supplies the official contract. |
| Retry a payment POST automatically after a 10-second timeout. | **Rejected** | A timeout does not prove the biller rejected the request; a second POST could charge twice. Query status and preserve the Unknown outcome instead. |
| Apply the same automatic retry policy to Push as SMS and Email. | **Corrected** | Retry behavior is limited to the channels with an agreed retry policy; Push is not silently given the SMS/Email retry assumptions. |
| Change a PayLink Failed payment to Completed automatically when the settlement file reports Success. | **Rejected** | Reconciliation flags the mismatch for review; Payment Processing retains ownership of payment-state and wallet-ledger changes. |
| Deduplicate notification events using only an in-memory lookup. | **Corrected** | Persist a stable event/channel key and enforce a unique database constraint so retries and concurrent consumers cannot send the same event twice. |
| Generate a random event ID for each TopUpNet callback delivery. | **Rejected / corrected** | Derive the event ID from the persisted callback ID so duplicate deliveries retain a stable identity. |

The current-pass implementation entries include concrete test evidence and local Git commit IDs in `docs/mohamed-tdd-evidence.md`. These are engineering review outcomes; team sign-off and PR review remain separate actions.


### Entry 10: Prevent Notification Sends on Event Replay

- **Date:** 2026-12-18
- **Author:** Mohamed — AI-assisted implementation record
- **Stage:** Notifications idempotency / event redelivery
- **Tool and model:** ChatGPT (GPT-6)
- **Request summary:** Verify that a redelivered payment outcome event remains idempotent even when handled by a newly constructed NotificationService.
- **AI output summary:** Added a stable SHA-256 source-event key, a unique `(event_key, channel)` database constraint, and duplicate handling for existing and concurrent records.
- **Engineering review (GPT-6, this revision):** **Fixed.** The database constraint is required to close the race that an in-memory or pre-insert lookup alone cannot prevent. The consumer only calls the provider when it creates the notification record.
- **Evidence:** `tests/unit/notifications/test_notifications.py::test_replayed_payment_event_is_idempotent_across_service_instances` (in the TDD evidence branch).
