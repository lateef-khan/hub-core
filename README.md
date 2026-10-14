# Hub Core

The Hub code that is the same for every company: the Launcher, the public chat, the thread list, the
Desk and CRM links, phone handoffs. It is a set of private libraries. The Implementation (for
example Spirit AI) is the host: it owns `Program.cs` and the web app, and plugs its own sign-in,
roles, and data into Hub Core's ports.

Start with [GLOSSARY.md](GLOSSARY.md) and the decisions in [docs/adr](docs/adr).

## Packages

| Package | What it holds |
|---|---|
| `HubCore.Abstractions` | The ports and the records they use |
| `HubCore` | The Hub logic |
| `HubCore.Chatwoot` | Chatwoot client SDK |
| `HubCore.Twenty.SignIn` | CRM sign-in add-on client SDK |
| `@hub-core/web` | The Hub web components |

## Build and test

```
dotnet build HubCore.slnx
dotnet test HubCore.slnx
```

`dotnet build` uses the AgentCore checkout at `../AgentCore`. Pass `-p:UseLocalAgentCore=false` to
build against the published `AgentCore.Hosting` package, as CI does. The build fails on any warning.

`HubCore.Dev.slnx` is the same solution plus the AgentCore projects, for editing both in one IDE. CI
cannot use it: the `../AgentCore` paths do not exist in a CI checkout.
