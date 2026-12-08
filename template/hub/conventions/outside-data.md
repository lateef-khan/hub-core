# Outside data

- Outside data that is not yet a saved document (a whitelisted method's JSON argument, an outside service's
  answer, a company hook's dict) enters through a pydantic model in the feature's `types/`, not through
  hand-written `isinstance`/`.get` checks. Use `extra="forbid"` when this repo owns the shape. Ignore
  unknown fields when the other side owns it. A bad shape becomes the feature's own error. A saved document
  is checked by its DocType; do not copy those checks into a model.
- A call from an ERP app to an outside service goes through `HttpSession` (`hub_erp.shared.http`): its
  default timeout, its retry of 429/502/503/504 and its one wrapper that turns no answer into the feature's
  own error. Caching stays per feature in `frappe.cache`. An outside service's own SDK (Avalara, boto3,
  Agno's `AgentOSClient`) keeps its own client.
- This applies to Python in the ERP apps. Rust reads outside data with serde models (Hub Core's
  `docs/conventions/rust.md`). Each repo's own `docs/conventions/index.md` lists the shapes it owns.

## What a model does not replace

- Business rules stay in the feature's code.
- Security gates (a signed link, a token) stay short and fail closed.
- A person never reads a pydantic `ValidationError`. Turn it into the feature's own message: a translated
  `_()` message at a desk or guest endpoint.
