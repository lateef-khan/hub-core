# Hub Core

Hub Core is the part of the Hub that is the same for every company: the Launcher, the public chat,
the thread list, the links to the Desk and the CRM, and the handoff from an Agent to staff or to a
person on the Phone System. It is a set of private libraries, not an app. The Implementation is the
host: it owns `Program.cs` and the web app, signs its Persons in, decides their access, keeps its
own data, and plugs all of that into Hub Core's ports. Hub Core owns no database.

Terms are in [GLOSSARY.md](GLOSSARY.md); the decisions behind them are in [docs/adr](docs/adr).

## Packages

| Package | What it holds |
|---|---|
| `HubCore.Abstractions` | The ports and the records they use |
| `HubCore` | The Hub logic (depends on the three below it) |
| `HubCore.Chatwoot` | Chatwoot client SDK |
| `HubCore.Twenty.SignIn` | CRM sign-in add-on client SDK |
| `@lateef-khan/hub-core-web` | The Hub web components (npm) |

The four NuGet packages and the npm package share one version, taken from the release tag
(`v0.1.0` gives `0.1.0`). Pushing a tag runs `.github/workflows/release.yml`.

## Develop Hub Core

```
dotnet build HubCore.slnx
dotnet test HubCore.slnx
```

`dotnet build` uses the AgentCore checkout at `../AgentCore`. Pass `-p:UseLocalAgentCore=false` to
build against the published `AgentCore.Hosting` package, as CI does. The build fails on any warning.
`HubCore.Dev.slnx` is the same solution plus the AgentCore projects, for editing both in one IDE;
CI cannot use it.

The web package is in `web/` (see [web/README.md](web/README.md)).

## Use Hub Core in an Implementation

### Locally, next to the Implementation

Check this repo out beside the Implementation (`../hub-core`) so an edit here shows up there with
no pack. In the Implementation's host `.csproj`:

```xml
<PropertyGroup>
  <UseLocalHubCore Condition="'$(UseLocalHubCore)' == ''">true</UseLocalHubCore>
  <HubCoreRoot Condition="'$(HubCoreRoot)' == ''">$(MSBuildThisFileDirectory)../../../hub-core</HubCoreRoot>
</PropertyGroup>

<ItemGroup Condition="'$(UseLocalHubCore)' == 'true'">
  <ProjectReference Include="$(HubCoreRoot)/src/HubCore/HubCore.csproj" />
</ItemGroup>
<ItemGroup Condition="'$(UseLocalHubCore)' != 'true'">
  <PackageReference Include="HubCore" Version="0.1.0" />
</ItemGroup>
```

Build with `-p:UseLocalHubCore=false` to build against the packages, as the Implementation's CI
does. A library that implements a port needs only `HubCore.Abstractions` (same two item groups,
with its own project).

For the web package, point at the checkout: `"@lateef-khan/hub-core-web": "file:../../../hub-core/web"`.

### From the private feeds

The packages live on GitHub Packages under the `lateef-khan` account. Reading them needs a token
with `read:packages` (a personal access token, or `GITHUB_TOKEN` in a workflow whose repository has
been given access to the packages). Keep the token in an environment variable, never in the file.

`nuget.config` in the Implementation:

```xml
<configuration>
  <packageSources>
    <add key="hub-core" value="https://nuget.pkg.github.com/lateef-khan/index.json" />
  </packageSources>
  <packageSourceCredentials>
    <hub-core>
      <add key="Username" value="lateef-khan" />
      <add key="ClearTextPassword" value="%HUB_CORE_TOKEN%" />
    </hub-core>
  </packageSourceCredentials>
</configuration>
```

`.npmrc` in the web app:

```ini
@lateef-khan:registry=https://npm.pkg.github.com
//npm.pkg.github.com/:_authToken=${HUB_CORE_TOKEN}
legacy-peer-deps=true
```

`legacy-peer-deps` is needed because of a zustand peer range, explained in the
[web README](web/README.md#install).

### Wire it up

Hub Core sits on AgentCore, so register AgentCore as the AgentCore README describes, then add Hub
Core. A minimal host with the Launcher, the thread list, and the public chat:

```csharp
builder.Services
    .AddHubCore(builder.Configuration)
    .UsePersonDirectory<MyPersonDirectory>()
    .UseEntryAgentPicker<MyEntryAgentPicker>()
    .UseLinkedUserStore<MyLinkedUserStore>()
    .AddCache()
    .AddLauncher()      // AddCrmSignIn() instead, when the CRM has the sign-in add-on
    .AddThreads()
    .AddPublicChat();

// ... your sign-in, then:
app.UseRateLimiter();
app.UseThreadSessions();   // after the token check
app.UseChatwootTurn("/v1/public/main/agui");   // with AddDesk or AddHandoffs
app.UseHubHost();
app.MapHubCore();          // maps the routes of every feature added above
app.MapHubPage();
```

Features, each one a call on the builder:

| Call | Adds |
|---|---|
| `AddLauncher()` / `AddCrmSignIn()` | `GET /v1/hub/apps`, `POST /v1/hub/{app}/sign-in`, Desk and CRM linking |
| `AddThreads()` | The thread list, `/v1/threads`, and the thread owner hook |
| `AddPublicChat()` | The Visitor's AG-UI route and the widget settings |
| `AddDesk()` | The Desk clients and the turn behind `UseChatwootTurn` (the features below add it) |
| `AddHandoffs()` | The tools that hand a chat to staff (bind them with `options.UseHubTools(services)` in AgentCore's options) |
| `AddPhone()` | The phone call on a Desk thread, the transfer to staff, the call back |
| `AddCache()` | A `HybridCache` (in memory; Redis when `Cache:Redis` is set), which `AddHandoffs` reads through |
| `AddProxyHeaders()` / `AddHubOpenApi()` | Optional: forwarded headers; the OpenAPI document of the routes |

If a feature's port is missing, the app stops at startup with
`Hub Core: <feature> needs <port>. Call builder.Use<Port><T>().`

## The ports to fill

The Implementation writes one class per port and registers it with `Use<Port><T>()` (scoped by
default; pass `ServiceLifetime.Singleton` for a port that holds no per-request state).

| Port | The Implementation answers | Needed by |
|---|---|---|
| `ICallerReader` | Who is the Caller (`Person` or `Visitor`)? Default `ClaimsCallerReader` reads the `NameIdentifier`, `Email`, and `Name` claims and the Visitor principal | Launcher, Threads |
| `IPersonDirectory` | The Person's name and email by id or email | Launcher; Handoffs with Phone |
| `IEntryAgentPicker` | Which AgentCore entry the Caller chats with, or none (the chat tile is then hidden) | Launcher |
| `ILinkedUserStore` | Reads and writes the Desk and CRM users linked to a Person | Launcher; Handoffs with Phone |
| `IPhoneSystem` | Transfer a call, list extensions, find a line's owner by email | Phone |
| `IPhoneCallHandler` | Not registered by you: your Phone System client calls every registered handler, from a scope per call event | Handoffs with Phone |
| `ILauncherTiles` | Optional extra Launcher tiles (`UseLauncherTiles<T>()`), such as a settings tile | none |

`HubCore.TestKit` in `tests/` has fakes of each port.

## The Desk image

Hub Core talks to the company's own Chatwoot. The company builds that image and copies the Hub
files into it. See [desk-image/README.md](desk-image/README.md); the contact guard is required.

## Configuration

Sections are bound from the `IConfiguration` given to `AddHubCore`. Environment variables use `__`
(`Chatwoot__Bot__ApiAccessToken`). Secrets stay out of the repo.

| Section | Keys | Used by |
|---|---|---|
| `Chatwoot` | `BaseUrl`, `AccountId` | Desk |
| `Chatwoot:Bot`, `:Service`, `:Admin` | `ApiAccessToken` of that Desk identity | Desk |
| `Chatwoot:Platform` | `PlatformToken` | Launcher (creates Desk users) |
| `Desk` | `InboxIdentifier` (Desk, widget); `InboxId` (Launcher, Phone) | Desk, Launcher, Phone |
| `Twenty` | `BaseUrl`, `PublicUrl`, `HubSecret` | `AddCrmSignIn` |
| `Hub` | `Host`, `DeskUrl`, `CrmUrl`, `ChatPath`, `ChatTitle`, `HubPagePath`, `HubOnlyPages` | Launcher |
| `PublicChat` | `PublicPrefix`, `Entry`, `VisitorHeader` (default `X-Hub-Visitor`), `Enabled`, rate limits | Public chat |
| `VisitorPhone` | `DefaultRegion` | Handoffs |
| `Callback` | `Promise`, `FallbackTeamId`, `Label`, `PhoneField` | Handoffs |
| `PhoneTransfer` | `Departments`, `TestTarget` | Phone |
| `Widget` | `AllowedOrigins`, `Path` | `UseWidgetFrameAncestors` |
| `ProxyHeaders` | `Enabled`, `ClientIpHeader` | `AddProxyHeaders` |
| `Cache` | `Redis` | `AddCache` |

A missing required key stops the app at startup and names the key.

## The web package

`@lateef-khan/hub-core-web` gives the Implementation its Vite app's parts; the Implementation keeps
the page shell, routing, and sign-in.

```tsx
import { HubAuthProvider, ChatApp, LauncherApp, WidgetApp } from "@lateef-khan/hub-core-web";
import "@lateef-khan/hub-core-web/style.css";
```

- `HubAuthProvider` wraps the signed-in parts and takes the Implementation's `getToken`, `caller`,
  `signOut`, and `loginUrl`.
- `ChatApp`: the staff chat and thread list. `LauncherApp`: the Launcher (`title`, `adminHint`).
- `WidgetApp`: the Visitor's chat; no provider needed (`welcome`, and `visitorKey` / `visitorHeader`
  if they differ from `hub.visitor` / `X-Hub-Visitor`).

Peer dependencies, styles, and the generated API client are in [web/README.md](web/README.md).
