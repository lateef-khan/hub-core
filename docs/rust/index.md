# Hub Core Rust

The docs of the Rust workspace in `rust/`: the `hub-agents` program and its features. The crates, the one
program and how to build and test are in [rust/README.md](../../rust/README.md).

Each page holds one topic. Open only the one you need.

| Page | What it holds |
|---|---|
| [program](program.md) | The ports and routes, the `hub` account, the jobs, and the shared `OPENWEBUI_HUB_*` settings |
| [failures](failures.md) | What happens when something fails: a feature that is off, a job that panics, a panic in a request or a call, `/health`, and the stop on SIGTERM |
| [inboxes](inboxes.md) | The company's inbox file: the channels, who answers each inbox, and how the features find them |
| [chat](chat.md) | Chat settings and the chat hand-off |
| [phone](phone/index.md) | Phone settings, transfers, the warm-up, how a call ends, the handoff note door, and the clock tool |
| [kb](kb.md) | Knowledge search settings and `kb.yaml` |
| [calls](calls.md) | The call log and GoTo settings |
| [goto-mcp](goto-mcp/index.md) | The GoTo MCP server, its call report tools for Claude: settings, what each count means, the queue cache, the Access app and how a person connects |
| [tunnel](tunnel.md) | The Cloudflare tunnel's rows to Open WebUI and the program |
| [desk](desk.md) | Staff sign-in to Chatwoot settings |
| [setup](setup/index.md) | The `setup` command, `agents.yaml`, skills, and what setup sets in Open WebUI |
| [telemetry](telemetry.md) | Logs, traces and metrics settings |
| [upgrading](upgrading.md) | Upgrading from the five programs |
| [agno](agno.md) | The `agno` crate: the programs' client for the Hub's AgentOS, a run in a session, signed with the program's own key |
| [agno-switch](agno-switch.md) | Agno for the chat and the phone: the switch per inbox and per phone line, its settings and the program's key |
| [sdk-crates](sdk-crates.md) | The rules for an SDK crate (`chatwoot`, `open-webui`, `goto`): resource groups, wire models, one `Error` enum, no app logic |
