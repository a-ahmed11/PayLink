# PayLink – Final Project Report

> Submission draft. Replace every `[TEAM TO COMPLETE]` field with actual team
> evidence before exporting this document to PDF. Do not claim test results or
> deployment success until the team has run the commands and saved the output.

## 1. Project overview
PayLink is a digital wallet and bill-payment backend. It supports accounts and
wallets, biller catalog, payment processing, external biller adapters, fees and
commissions, notifications, and reconciliation.

## 2. Architecture
The system is a modular monolith built with Python, FastAPI and SQLAlchemy.
Business modules own their routes and services. SQLite is used for the student
local deployment. Alembic stores schema changes in the repository. External
biller APIs are represented by three mock services: ElectroCo, AquaCo and
TopUpNet.

Notifications and payment/reconciliation events use an event-driven approach.
The in-process event bus remains available for unit tests. Docker Compose uses
RabbitMQ durable queues so event publishers and handlers communicate through a
broker during the full-stack demonstration.

## 3. Design patterns
| Pattern | Project use | Benefit |
|---|---|---|
| Adapter | Biller-specific adapters | Keeps external API formats away from payment logic. |
| Factory | Biller adapter selection | Creates the correct adapter from configuration. |
| Strategy | Fee calculation | Allows fee rules to vary without rewriting payment flow. |
| State | Payment status transitions | Keeps allowed payment transitions explicit. |
| Observer / Event Bus | Payment outcome notifications | Separates notification work from payment processing. |
| Command | Retry operations | Encapsulates retry attempts and their execution. |

Use the existing pattern documents under `docs/patterns/` for the detailed
before/prompt/critique/final-code evidence required by the brief.

## 4. Database and migrations
The schema contains the SQLAlchemy models imported by `app.models`. Alembic
revision `0001_initial_schema` establishes a baseline and safely brings older
project databases forward for the known legacy columns. Future schema changes
must be added as new Alembic revisions; do not edit an already-applied revision.

## 5. Testing and quality
- Domain coverage target: at least 70%.
- CI runs Ruff, Python compilation, the existing pytest suite, coverage gate,
  and Docker Compose image builds.
- [TEAM TO COMPLETE] Paste the latest successful GitHub Actions run URL.
- [TEAM TO COMPLETE] Paste actual total tests passed/failed and measured coverage.
- [TEAM TO COMPLETE] Summarize the eight hard-case test results from the brief.

## 6. ElectroCo API v2 change
The ElectroCo v2 contract is implemented behind the ElectroCo adapter and mock.
The intended change boundary is the integration adapter/configuration and mock
contract. [TEAM TO COMPLETE] Confirm the exact changed-file list using
`git diff --name-only <phase-1-tag>..HEAD` and attach the output. Do not state
that no other module changed unless the diff proves it.

## 7. CI/CD and local deployment
GitHub Actions checks every push and pull request, runs lint/tests/coverage and
builds the four application/mock images. A Windows self-hosted runner can deploy
the stack after a successful push to `main`. The deployment script checks
`/health`; the rollback script recreates the previously built local images.

## 8. Deployment comparison
See `docs/DEPLOYMENT_COMPARISON.md` for local Compose versus a cloud VM and a
managed container service in cost, scaling and risk.

## 9. AI use and lessons learned
The team used AI for code review, migration and deployment scaffolding, test
ideas, and documentation. AI suggestions were reviewed against the project
brief and existing code. [TEAM TO COMPLETE] Add at least five genuine prompt-log
entries with accepted/fixed/rejected decisions and reasons. Do not invent
rejected suggestions or numerical productivity claims.

## 10. Conclusion
The final submission should be considered complete only after a clean clone can
start the Compose stack, the API and mock billers pass health checks, the
GitHub Actions run is green, the required payment/refund demo succeeds, and the
final report and video have been reviewed by the team.
