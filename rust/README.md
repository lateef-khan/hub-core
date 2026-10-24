# Hub Core Rust

One Cargo workspace for the programs and SDKs that run next to Chatwoot, Open WebUI and the phone
system. Hub Core is for every company, so nothing here names a company: company values come from
settings.

## Crates

| Crate | What it is |
|---|---|
| `hub-settings` (`crates/settings`) | Reads a program's settings from the environment; a missing setting stops the program and names the variable |
| `chatwoot` | Chatwoot SDK: contacts, conversations, messages, teams, inboxes, the Platform API, office hours |
| `open-webui` | Open WebUI SDK: chats, completions with the live socket, models, groups, users, tool servers, functions |
| `goto` | GoTo SDK: sign-in, web calls (blind transfer), voice admin, channels, subscriptions, call reports |

The programs (`glue`, `sideband`, `kb`, `calls`, `desk`, `setup`) are added as they are built.

## Build and test

Run these in this folder:

```sh
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

On a machine with little free memory, add `-j 2` to `cargo clippy` and `cargo test`. CI runs the
same three commands.

## Rules

The rules every crate follows are in [CLAUDE.md](../CLAUDE.md).
