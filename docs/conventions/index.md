# Hub Core's own conventions

The shared conventions are in [template/hub/conventions/index.md](../../template/hub/conventions/index.md).
The root `CLAUDE.md` loads them too, and copier ships them to every company repo's `hub/conventions/`. This
page holds only what is Hub Core's own.

- Hub Core owns the shapes of `Shipment`, `hub_erp_company`, `hub_erp_external_apps`, `hub_erp_ask_first`,
  `hub_erp_agents` and Agno's `agents.json`, so their pydantic models forbid extra fields.
- When you change Rust (`rust/`), read [docs/conventions/rust.md](rust.md).
