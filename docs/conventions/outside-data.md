# Outside data

- Outside data that is not yet a saved document (a whitelisted method's JSON argument, an outside service's
  answer, a company hook's dict) enters through a pydantic model in the feature's `types/`, not hand-written
  `isinstance`/`.get` checks: `extra="forbid"` when Hub Core owns the shape, unknown fields ignored when the
  other side owns it. A bad shape becomes the feature's own error. A saved document is checked by its DocType;
  do not copy those checks into a model.
- A call from the ERP app to an outside service goes through `HttpSession` (`hub_erp/shared/http.py`): its default
  timeout, its retry of 429/502/503/504 and its one wrapper that turns no answer into the feature's own error.
  Caching stays per feature in `frappe.cache`. An outside service's own SDK (Avalara, boto3) keeps its own client.
- Where it applies: Python in the ERP app (`erp-app/`). Rust reads outside data with serde models
  ([rust.md](rust.md), [docs/rust/sdk-crates.md](../rust/sdk-crates.md)).
- Who owns a shape: Hub Core owns `Shipment`, `hub_erp_company`, `hub_erp_external_apps` and
  `hub_erp_ask_first`, so their models forbid extra fields. Each outside service owns its answers, so a model
  of their data ignores unknown fields.

## What a model does not replace

- Business rules (the address cleaning in `geolocation/normalize.py`, the warranty rules) stay in the feature's code.
- Security gates (the signed links) stay short and fail closed.
- A person never reads a pydantic `ValidationError`. Turn it into the feature's own message: a translated `_()`
  message at a desk or guest endpoint.
