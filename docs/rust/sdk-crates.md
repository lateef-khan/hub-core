# SDK crates

The rules for an SDK crate (`chatwoot`, `open-webui`, `goto`, `agno`). The rules for every Rust change are in
[docs/conventions/rust.md](../conventions/rust.md).

- An SDK crate has resource groups (`client.contacts()`), serde wire models, one `Error` enum
  (`thiserror`) and no app logic.
  - An SDK's public API never takes or returns `serde_json::Value`.
  - A wire model is a `Deserialize`/`Serialize` struct that copies the JSON shape: `Option` for an
    optional field, unknown fields ignored.
  - Summaries, projections and decisions (what a call means, whether it is worth a note) live in the
    program that uses them, not in the SDK.
  - The one allowed `Value` is a named `#[serde(flatten)] extra` map. It keeps the fields we do not
    own when a program reads a record, changes it and writes it back.
