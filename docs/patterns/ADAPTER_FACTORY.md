# Design Patterns: Adapter and Factory

## Adapter Pattern

**Problem:** ElectroCo uses REST/JSON, AquaCo uses SOAP-style XML over HTTP, and TopUpNet uses REST/JSON with an asynchronous callback. Allowing Payment Processing to know each provider's protocol would couple core business logic to external providers.

**Before:** Payment Processing would need provider-specific branches, payload field names, response parsing, and error-code handling.

**Solution:** `BillerAdapter` defines `inquire`, `pay`, and `query_status`. `ElectroCoAdapter`, `AquaCoAdapter`, `TopUpNetAdapter`, and `ElectroCoV2Adapter` translate their provider protocol to PayLink-normalized results.

**AI implementation prompt:** "Implement a Python asynchronous adapter per biller behind the existing BillerAdapter contract. Keep external protocol details inside each adapter, normalize results, preserve Decimal money handling, and distinguish timeout from a confirmed failure. Do not invent undocumented production APIs; document any test-only mock contract."

**Critique / corrections:** A generic retry of the payment POST was rejected because it can duplicate a charge. Timeout must raise a distinct error and be resolved by a status query/reconciliation. A timeout must not be normalized to Failed. The mock endpoint and field names are explicitly labelled as local assumptions because the brief does not include complete provider API schemas.

**Final code:** `app/integrations/base_adapter.py`, `http.py`, `electroco_adapter.py`, `aquaco_adapter.py`, `topupnet_adapter.py`, `electroco_v2_adapter.py`.

**Tests:** `tests/unit/integrations/test_biller_adapters.py`, `test_electroco_v2.py` and adapter/mock integration tests.

## Factory Pattern

**Problem:** Callers need the right adapter without constructing provider implementations or importing each concrete class.

**Solution:** `BillerFactory` registers adapter implementations under normalized names. `create()` returns the registered adapter. Configuration is isolated in `app/integrations/container.py`.

**AI implementation prompt:** "Create an extensible registry/factory for BillerAdapter instances with dependency injection, normalized biller names, clear unsupported-biller errors, and unit tests. Adding a new adapter must not require changing the factory's selection logic."

**Critique / corrections:** The Factory does not silently create unknown providers or contain a hard-coded chain of `if/elif` clauses. Concrete adapters are wired in a composition root from environment settings. The current registry returns registered instances; if the team requires per-request construction, a provider/callable registration can be introduced.

**Final code:** `app/integrations/biller_factory.py`, `container.py`.

**Tests:** `tests/unit/test_biller_factory.py`, `test_factory_container.py`.
