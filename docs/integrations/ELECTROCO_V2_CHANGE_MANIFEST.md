# ElectroCo API v2 Change Request – File Manifest

The Student Brief requires the ElectroCo v2 change to be absorbed by changing only the
ElectroCo integration, not Payment Processing or other business modules. The following
list is the v2-specific implementation surface in this source snapshot.

## Files changed for v2

| File | v2-specific change |
|---|---|
| `app/integrations/electroco_v2_adapter.py` | New adapter for renamed JSON fields, piaster amounts and request signing. |
| `app/integrations/container.py` | Loads the configured ElectroCo adapter variant through the integration composition root. |
| `config/billers.json` | Adds the ElectroCo `v2` adapter variant and signing-secret environment variable. |
| `app/mocks/electroco.py` | Adds local v2 mock endpoints and signature verification while retaining v1 mock endpoints. |
| `.env.example` | Documents the local `ELECTROCO_V2_SIGNING_SECRET` setting without including a real secret. |
| `tests/unit/integrations/test_electroco_v2.py` | Verifies request signing, piaster conversion and invalid fractional-piaster rejection. |
| `docs/integrations/BILLER_MOCK_CONTRACT.md` | Documents the v2 mock field map, amount conversion and provisional signing contract. |

## Business modules not changed by the v2 adapter

The v2 change does not require v2-specific edits to:

- `app/payments/`
- `app/wallet/`
- `app/accounts/`
- `app/billers/`
- `app/fees/`
- `app/notifications/`
- `app/reconciliation/`

The normalized `BillerAdapter` contract is the boundary: Payment Processing continues to
call the same adapter interface regardless of ElectroCo API version. `container.py`
selects the version from configuration/environment; the other billers continue using their
own adapters.

## Verification

```bash
python -m pytest -q tests/unit/integrations/test_electroco_v2.py
```

The test runs the ElectroCo v2 adapter against the local FastAPI mock, checks the signed
request path and confirms EGP-to-piaster conversion. It also rejects amounts that cannot
be represented as an integer number of piasters.

## Contract limitation

The brief specifies changed field names, piasters and request signing, but does not give
exact v2 field names or the signature canonicalization/algorithm. The defaults currently
used (`meterId`, `clientReference`, `amountPiasters`, HMAC-SHA256) are therefore a
provisional mock contract. Confirm them with the instructor before claiming integration
against an official provider contract.
