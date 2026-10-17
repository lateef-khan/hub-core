# Hub Core Build Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> This is a **short plan** (owner's choice, 2026-10-13): it names files, links to cut, ports, and tests per task. It has no code. The code already exists in SpiritAI; each task copies it, cuts the named links, and proves it with the moved tests.

**Goal:** Build the private `hub-core` repo: the Hub code that is the same for every company, copied out of SpiritAI, with no sign-in, roles, database, GoTo, or Spirit names in it.

**Architecture:** Hub Core is a set of libraries (ADR 0001). The Implementation (Spirit AI) is the host: it owns `Program.cs` and the Vite app and fills Hub Core's ports. Hub Core owns no database (ADR 0005) and never sees sign-in or roles (ADR 0002).

**Tech Stack:** .NET 10, ASP.NET Core, AgentCore (`AgentCore.Hosting`), xunit.v3; React 19 + Vite 7 + Vitest 4 + Tailwind 4 + assistant-ui; private GitHub Packages (NuGet + npm) on `lateef-khan`.

**Spec:** `GLOSSARY.md` and `docs/adr/0001`–`0006` in this repo. Read both first.

**Source:** SpiritAI at `/mnt/HDD/Projects/SpiritAI`, base commit `a7c0f8cc`. Paths below that start with `src/SpiritAI/`, `src/web/` or `tests/SpiritAI.Tests/` are in SpiritAI. Every other path is in hub-core.

## Global Constraints

- **Touch nothing in SpiritAI, the Twenty fork, or Spirit's Chatwoot image** until Chunk 6, and Chunk 6 starts only when the owner says so.
- Copy, do not `git mv`. SpiritAI keeps its history; hub-core starts fresh.
- No `Spirit`, `spirit`, `Neon`, `neon_auth`, `GoTo`, `goto`, `Sage`, `DAB`, `spiritfitness` in hub-core code, tests, comments, resource names, cache keys, routes, headers, or env names. Done-check for every task (the **name check**): `grep -rniE "spirit|neon|goto" src tests web/src desk-image` and `grep -rniwE "sage|dab" src tests web/src desk-image` both print nothing.
- No reference to a `DbContext`, EF Core, Npgsql, or raw SQL in `src/`.
- `dotnet build` fails on any warning (`TreatWarningsAsErrors=true`). Ask the owner before any `NoWarn` or `#pragma warning disable`.
- Generic names: `/auth/hub/...`, `/hub/sign-out`, `HUB_ORIGIN`, `HUB_LOGIN_URL`, header default `X-Hub-Visitor`, browser key default `hub.visitor`.
- Namespaces match folders: `HubCore.<Folder>`, `HubCore.Chatwoot`, `HubCore.Twenty.SignIn`.
- Glossary words in code and docs: Hub, Hub Core, Implementation, Launcher, Desk, CRM, Agent, Phone System, Person, Visitor, Caller, Linked user, Local sign-in.
- Keep comments sparse; do not copy comments that restate code.
- Tests: only with an outside source of truth (recorded payloads, known literals). Never assert that something is absent.
- Commit after each task. No AI attribution in commits.
- While this plan runs, SpiritAI keeps changing. At the end of each chunk, run `git -C /mnt/HDD/Projects/SpiritAI log --oneline a7c0f8cc..HEAD -- <moved paths>` and copy any change to moved files.

## Production conventions (owner, 2026-10-14)

- **Packages:** `HubCore.Abstractions` (ports + their records only; depends on nothing but `Microsoft.Extensions.*` abstractions), `HubCore` (the Hub logic), `HubCore.Chatwoot` (Chatwoot SDK), `HubCore.Twenty.SignIn` (CRM sign-in add-on SDK), `@lateef-khan/hub-core-web`.
- **Clients are standalone SDKs.** `HubCore.Chatwoot` and `HubCore.Twenty.SignIn` reference neither `HubCore` nor `HubCore.Abstractions`. Typed `HttpClient` through `IHttpClientFactory`; options validated at startup (`ValidateDataAnnotations().ValidateOnStart()`); their own exception types; one entry call each (`AddChatwootClient`, `AddTwentySignIn`) with an `IConfiguration` overload and an `Action<TOptions>` overload. No interface over a client class: tests fake HTTP with `ReplayingHandler`/`RoutingHandler`.
- **SDKs are real SDKs (ADR 0007, owner 2026-10-14).** Applies to every outside-service package:
  - One root client per vendor (`ChatwootClient`, `TwentyHubClient`) registered by `Add<Vendor>Client`. Resource groups hang off it as get-only properties (`client.Conversations`, `client.Contacts`, `client.Platform.Users`, `client.Public.Contacts`); each group is a `public sealed` class with an internal constructor.
  - Method names follow the vendor's API reference (`Conversations.GetAsync`, `Conversations.ToggleStatusAsync`, `Messages.CreateAsync`), one method per endpoint the Hub uses today (YAGNI on endpoints, never on shape).
  - Models mirror the vendor JSON for the fields used, live in `<Package>.Models`, carry no `Chatwoot`/`Twenty` prefix, and hold no Hub meaning (no `Refusal`, `Open`, channel stamp helpers).
  - Request bodies are model types too (`CreateMessageRequest`), never anonymous objects.
  - One `<Vendor>ApiException : HttpRequestException` with `StatusCode` and `ResponseBody`, thrown for every non-success response and for a success reply the SDK cannot read (wrap the `JsonException` as inner exception).
  - Every `Add<Vendor>Client` overload returns the `IHttpClientBuilder`.
  - Separate vendor APIs get separate surfaces with their own credentials in options (Chatwoot: Application API under the root, `Platform` and `Public` groups).
  - Account id and tokens live in options; anything the Hub chooses (which inbox, which team) is a method argument.
  - Paged list endpoints take a `page` argument and return one page (`PagedResult<T>`); callers loop.
  - SpiritAI's "one vendor client class" rule does not apply in hub-core.
- **Visibility:** every type is `internal sealed` unless a caller outside the package needs it. `InternalsVisibleTo` the package's own test project only.
- **Public API tracking:** every packable project uses `Microsoft.CodeAnalysis.PublicApiAnalyzers` with `PublicAPI.Shipped.txt` / `PublicAPI.Unshipped.txt`, as AgentCore does. XML docs on every public type and member.
- **One builder:** `IHubCoreBuilder AddHubCore(this IServiceCollection, IConfiguration)`; feature calls hang off it (`.AddLauncher()`, `.AddPublicChat()`, `.AddThreads()`, `.AddDesk()`, `.AddPhone()`, `.AddHandoffs()`); port registration hangs off it too (`.UsePersonDirectory<T>()`, `.UseEntryAgentPicker<T>()`, `.UseLinkedUserStore<T>()`, `.UsePhoneSystem<T>()`, `.UseCallerReader<T>()` with `ClaimsCallerReader` as default). `app.MapHubCore()` maps every added feature's routes. Service-collection extension classes live in namespace `Microsoft.Extensions.DependencyInjection`; app-builder ones in `Microsoft.AspNetCore.Builder`.
- **Ports fail fast:** `AddHubCore` registers a hosted-service check; at startup, each added feature's required ports must be registered, or the app stops with `"Hub Core: <feature> needs <port>. Call builder.Use<Port><T>()."`
- **Packages build deterministic with Source Link** and symbol packages, as AgentCore does.
- **Tests:** one test project per package — `tests/HubCore.Chatwoot.Tests`, `tests/HubCore.Twenty.SignIn.Tests`, `tests/HubCore.Tests` (covers `HubCore` and `HubCore.Abstractions`). Shared helpers live in `tests/HubCore.TestKit` (packable since the six-package release check).

## Model per task (owner, 2026-10-14)

- Implementers: **Sonnet 5.5, high effort**, except **Task 6 (ports and builder)** and **Task 13 (Launcher cuts)**: **Opus 5.5**.
- Per-chunk reviewer: **Opus 5.5, medium effort**.
- Final whole-branch review: **Opus 5.5, high effort**.

## Changes from the grilling answers (owner accepted, 2026-10-14)

The code map found 4 places where the agreed design needs a small change. The plan uses the change; say no at review to undo it.

1. **No `HubCore.Twenty` project yet.** Spirit has no plain Twenty client: every Twenty call is a fork-only endpoint. So only `HubCore.Twenty.SignIn` is built. A plain client comes when a feature needs one.
2. **No Permission port yet.** No Hub Core endpoint checks a permission today. The Launcher chat tile shows when the entry Agent picker returns an Agent; the Settings tile is Spirit's own tile. The Permission term stays in the glossary; the port is built when a Hub Core feature needs one. ADR 0002 gets a line saying so.
3. **The Phone System port grows.** Today `IPhoneSystem` has only transfer and list extensions. The ring alert and "callback called" notes also need call events and the line owner's email, so the port gets a call-events part (Task 12).
4. **Call log and the widget transcript sweeper stay in Spirit.** The call log reads GoTo reports only. The sweeper runs SQL on AgentCore tables, and Hub Core has no database.

## Ports (the plug points the Implementation fills)

All live in `src/HubCore.Abstractions/` (namespace `HubCore`), except `ClaimsCallerReader`, which lives in `src/HubCore/Callers/`. Names are final; later tasks use them.

| Port | Members (shape) | Replaces in SpiritAI |
|---|---|---|
| `ICallerReader` | `Caller? Read(ClaimsPrincipal)`; `Caller(string Id, string? Email, string? Name, CallerKind Kind)`; `CallerKind { Person, Visitor }`. Default `ClaimsCallerReader` reads `NameIdentifier`, `Email`, `Name` claims and the Visitor principal. | `Threads/CallerPrincipal.cs`, `HubEndpoints.cs:131` |
| `IPersonDirectory` | `Task<PersonCard?> FindAsync(string personId, CancellationToken)`; `Task<PersonCard?> FindByEmailAsync(string email, CancellationToken)`; `PersonCard(string Id, string Name, string Email)` | neon_auth SQL in `Hub/LinkPerson.cs:155`, `Handoffs/Callback/CallStaff.cs:33` |
| `IEntryAgentPicker` | `ValueTask<string?> PickAsync(ClaimsPrincipal, CancellationToken)` returns an AgentCore entry name or null | `Access/AgentEntryHook.cs`, `Permissions.AgentOf` in `HubEndpoints.cs:69` |
| `ILinkedUserStore` | `Task<LinkedUser?> GetAsync(string personId, string app, ct)`; `Task<IReadOnlyList<LinkedUser>> ListAsync(string personId, ct)`; `Task<LinkedUser?> FindByExternalIdAsync(string app, string externalId, ct)`; `Task<LinkResult> SaveAsync(LinkedUser, ct)` where `LinkResult { Saved, TakenByAnotherPerson }`; `Task DeleteAsync(string personId, string app, ct)`. `LinkedUser(string PersonId, string App, string ExternalId, bool Ready)` | `db.LinkedUsers` in `Hub/HubEndpoints.cs`, `Hub/LinkPerson.cs` (incl. the Npgsql unique-violation catch at `:109`), `spirit.linked_user` join in `CallStaff.cs:34` |
| `IPhoneSystem` | existing two members (copied from `Calls/IPhoneSystem.cs`) plus `Task<string?> FindLineOwnerEmailAsync(string lineId, CancellationToken)` | `GoToStaffDirectory.FindEmailAsync` in `CallStaff.cs` |
| `IPhoneCallEvents` handler | `IPhoneCallHandler` with `Task OnCallAsync(PhoneCall call, CancellationToken)`; `PhoneCall(string CallId, PhoneDirection Direction, string? OutsideNumber, IReadOnlyList<PhoneLine> Lines)`; `PhoneLine(string LineId, PhoneLineState State)`; `PhoneLineState { Ringing, Answered, Ended }`. The Implementation's phone client calls every registered `IPhoneCallHandler`. | `IGoToCallHandler`, `GoToCall`, `GoToCallLine` in `Handoffs/Callback/*` |

`IPhoneSystem.TransferAsync` takes AgentCore's `ChannelCommandContext` today. `HubCore.Abstractions` must not reference AgentCore: Task 6 replaces it with a Hub Core record `PhoneTransfer` holding only the fields `GoToPhoneSystem.TransferAsync` reads (check `src/SpiritAI/GoTo/GoToPhoneSystem.cs`), and `HubCore` maps the context onto it.

Shapes for `PhoneCall` copy only the fields `CallRingAlert.cs` and `CallbackCalled.cs` read today; check them at Task 12 and adjust the record, not the handlers' logic.

## Review Focus

1. **A returning Spirit Visitor keeps the chat.** With header `X-Spirit-Visitor` and key `spirit.visitor` set in options, an old browser's visitor id still resumes its thread. Test in Task 9 (backend) and Task 16 (web).
2. **A plain Twenty, no SignIn add-on.** The Launcher lists the CRM tile as a new-tab link and `/v1/hub/crm/sign-in` answers 404, not 500. Test in Task 13.
3. **A Visitor or an anonymous request on staff routes.** `/v1/threads`, `/v1/hub/apps` answer 401 for a Visitor principal and for no principal. Test in Task 8 and Task 13.
4. **The entry Agent picker returns null.** The chat tile is hidden, and a chat turn with no requested entry leaves the gate alone (same as SpiritAI today). Test in Task 11 and Task 13.
5. **A phone line with no Person.** A ring event for a line whose owner email has no `PersonCard` or no ready Desk link posts the ring note with no mention and does not throw. Test in Task 12.

---

## Chunk 0 — Repo skeleton

### Task 1: Solution, build props, CI

**Files:**
- Create: `Directory.Build.props`, `Directory.Packages.props`, `.editorconfig`, `.gitignore`, `HubCore.slnx`, `.github/workflows/ci.yml`, `README.md` (replace)
- Copy pattern from: `/mnt/HDD/Projects/AgentCore/Directory.Build.props`, `Directory.Packages.props`, `.editorconfig`; `/mnt/HDD/Projects/SpiritAI/Directory.Build.props` (`UseLocalAgentCore`, `AgentCoreRoot`)

**Interfaces:**
- Produces: MSBuild properties `UseLocalAgentCore` (default `true`), `AgentCoreRoot` (default `../AgentCore`); central package versions; `AgentCore.Hosting` pinned to the version SpiritAI uses (`0.17.0`), `Microsoft.Extensions.AI` `10.10.0`.

- [ ] Write `Directory.Build.props` per **Production conventions**: net10.0, Nullable, ImplicitUsings, `TreatWarningsAsErrors`, `EnforceCodeStyleInBuild`, `AnalysisLevel=latest-recommended`, `GenerateDocumentationFile`, MinVer (`MinVerTagPrefix=v`), `IsPackable=false` by default, package metadata (no license expression: private), Source Link, `IncludeSymbols` + snupkg, `Deterministic`, `ContinuousIntegrationBuild` in CI, `PublicApiAnalyzers` for packable projects, `RepositoryUrl https://github.com/lateef-khan/hub-core`.
- [ ] Write `Directory.Packages.props` with central versions copied from SpiritAI's csproj and test csproj.
- [ ] Write `HubCore.slnx` listing `src/*` and `tests/*` (and the `../AgentCore/src/AgentCore.*` projects, as SpiritAI does).
- [ ] Write `ci.yml`: on PR and push to main; `dotnet build -p:UseLocalAgentCore=false` then `dotnet test -p:UseLocalAgentCore=false`; web job added in Task 14.
- [ ] Run `dotnet build HubCore.slnx` with no projects yet: expect success. Commit `chore: repo skeleton`.

### Task 2: Test kit

**Files:**
- Create: `tests/HubCore.TestKit/HubCore.TestKit.csproj` (class library, not packable, not a test project; refs xunit.v3 3.2.2 core, AspNetCore.TestHost 10.0.0). Each test project made later references it and adds xunit.v3 3.2.2, runner 3.1.5, Test.Sdk 18.8.1.
- Copy into `tests/HubCore.TestKit/`: `ReplayingHandler.cs`, `RoutingHandler.cs`, `CapturingLogger.cs`, `CapturingLoggerProvider.cs`, `NoWaitClock.cs`, `TestHybridCache.cs`, `NoModels.cs` (from `tests/SpiritAI.Tests/`)
- Create: `tests/HubCore.TestKit/TestTimeProvider.cs` (lift the class out of `tests/SpiritAI.Tests/Auth/NeonAuthTestKit.cs`)

**Interfaces:**
- Produces: `ReplayingHandler` with its `Folder` default changed from `"Chatwoot"` to a required argument.

- [ ] Copy the helpers; namespace `HubCore.TestKit`; make them `public`.
- [ ] `dotnet build`: no warnings. Commit `test: test kit`.

---

## Chunk 1 — Outside-app clients and the Desk image

### Task 3: `HubCore.Chatwoot` (Opus — rebuild as a real SDK)

> First version (commit db44769) was a copy of SpiritAI's client. The owner rejected that shape. Rebuild it under **SDKs are real SDKs**; keep only what the conventions allow.

**Files:**
- Create: `src/HubCore.Chatwoot/HubCore.Chatwoot.csproj` (IsPackable true; no reference to `HubCore*`), `tests/HubCore.Chatwoot.Tests/HubCore.Chatwoot.Tests.csproj`
- Source of truth for which endpoints, bodies and JSON fields exist: `src/SpiritAI/Chatwoot/*.cs` (read, do not copy the shape) and the recorded payloads in `tests/SpiritAI.Tests/Chatwoot/Payloads/`.
- Replace: everything under `src/HubCore.Chatwoot/` from db44769. `CallbackQueue` is not in the SDK (it is Hub logic; Task 11, as settings).
- Tests: copy `Chatwoot/ChatwootClientTests`, `ChatwootClientPhoneContactTests`, `DeskUsersTests`, `ChatwootStaffNameTests`, `ChatwootPayloads.cs`, `Chatwoot/Payloads/*.json` (41 files) into `tests/HubCore.Chatwoot.Tests/`; add the payload copy rule to its csproj.

**Interfaces:**
- Produces: `ChatwootClient` with resource groups covering every Chatwoot endpoint SpiritAI's `src/SpiritAI/Chatwoot/*.cs` and `DeskUsers.cs` call today (Application API: contacts, contact conversations, conversations, messages, labels, custom attributes, assignments, toggle status, teams, agents, inbox members, inboxes, search; Platform API: users, account users, user login; Public API: inbox contacts, conversations, messages); `HubCore.Chatwoot.Models`; `ChatwootOptions` (section `"Chatwoot"`, validated at startup: `BaseUrl`, `AccountId`, `ApiAccessToken`, `PlatformToken`); `ChatwootApiException`; `AddChatwootClient(IServiceCollection, IConfiguration)` and `AddChatwootClient(IServiceCollection, Action<ChatwootOptions>)`.
- Produces for later tasks: `docs/superpowers/sdd/plan/chatwoot-sdk-map.md` — a table: every public member of SpiritAI's old `ChatwootClient`, `ChatwootConversationTags`, `ChatwootPhoneContacts`, `ChatwootNotes`, `ChatwootLines`, `ChatwootStaffName`, `DeskUsers` → the SDK calls that replace it, and which Hub Core task rebuilds the Hub rule on top (Task 10 Desk layer for turn/lines/notes/channel stamp/staff name/hand to staff; Task 11 for tags and phone contacts used by tools; Task 13 for Desk user provisioning).

- [ ] Design the resource groups and models from the endpoint list; write the SDK.
- [ ] SDK tests: per endpoint, the request (method, path, query, body JSON, auth header) and the parsed model, using the recorded payloads through `ReplayingHandler`/`RoutingHandler`; non-success → `ChatwootApiException` with status. Old Hub-rule tests (staff name, lines, notes markers, hand to staff) leave this project; list them in the map for Tasks 10–13.
- [ ] Write `chatwoot-sdk-map.md`.
- [ ] `ChatwootClientPhoneContactTests` uses `AnsweringHandler` from `tests/SpiritAI.Tests/GoTo/`: copy it into `tests/HubCore.TestKit/AnsweringHandler.cs`; change the `"GoTo call …"` marker literal in the test to `"Phone call …"` (the marker is test data).
- [ ] The channel stamp (`content_attributes`) is a plain dictionary on the message models; reading/writing the Hub's stamp is Task 10.
- [ ] Run `dotnet test tests/HubCore.Chatwoot.Tests`: all pass. Fill `PublicAPI.Unshipped.txt`. Commit `feat(chatwoot): rebuild as a production SDK`. Run the name check. Commit `feat(chatwoot): Chatwoot client`.

### Task 4: `HubCore.Twenty.SignIn` (apply **SDKs are real SDKs**: root `TwentyHubClient` with `Users.CreateAsync`, `Users.DeleteAsync`, `SignIn.CreateUrl`; `TwentyApiException`)

**Files:**
- Create: `src/HubCore.Twenty.SignIn/HubCore.Twenty.SignIn.csproj` (IsPackable true; no reference to `HubCore*`), `tests/HubCore.Twenty.SignIn.Tests/`
- Copy: `src/SpiritAI/Twenty/CrmUsers.cs`, `TwentyOptions.cs`, `CrmRefusedException.cs`, `CrmUnavailableException.cs`, `src/SpiritAI/Hub/HubNote.cs`
- Tests: `Twenty/CrmUsersTests`, `Hub/HubNoteTests` and their recorded payloads

**Interfaces:**
- Consumes: none from Hub Core (cut `CrmUsers` → `HubOptions`: take `CrmUrl` from `TwentyOptions.BaseUrl`).
- Produces: `CrmUsers` (`CreateUserAsync`, `DeleteUserAsync(string, ct)`, `SignInUrl(string)`), `TwentySignInOptions` (section `"Twenty"`: `BaseUrl`, `HubSecret`; validated at startup), `AddTwentySignIn(IServiceCollection, IConfiguration)`. The Launcher glue (`crm` sign-in) is in `HubCore`, Task 13, so this package stays standalone.

- [ ] Rename routes: `/auth/spirit/users` → `/auth/hub/users`, `/auth/spirit` → `/auth/hub`. Update the recorded test payload URLs to match.
- [ ] Run tests: pass. Run the name check. Commit `feat(twenty): CRM sign-in add-on`.

### Task 5: `desk-image/`

**Files:**
- Create: `desk-image/README.md`, `desk-image/initializers/hub_public_contact_guard.rb` (copy of `chatwoot/initializers/spirit_public_contact_guard.rb`), `desk-image/initializers/hub_glue.rb` (copy of `chatwoot/initializers/spirit_hub.rb`), `desk-image/Dockerfile.example` (copy of `chatwoot/Dockerfile` minus the logo line)

- [ ] Rename inside the Ruby: `SPIRIT_HUB_ORIGIN` → `HUB_ORIGIN`, `SPIRIT_HUB_LOGIN_URL` → `HUB_LOGIN_URL`, `/spirit/sign-out` → `/hub/sign-out`, module/class names → `Hub…`.
- [ ] README: the guard is **required** (why: the public contact API lets a stranger attach a caller to someone else's contact); the glue is **optional** (framing, redirect to Hub login, sign-out); both env vars are required when the glue is in.
- [ ] Check: `ruby -c` on both files. Run the name check. Commit `feat(desk-image): files for the company's Chatwoot image`.

---

## Chunk 2 — Core ports and request plumbing

### Task 6: `HubCore.Abstractions`, `HubCore`, ports, and the builder (Opus)

**Files:**
- Create: `src/HubCore.Abstractions/HubCore.Abstractions.csproj` (IsPackable true; refs only `Microsoft.Extensions.*.Abstractions` and the shared framework types it needs) — every type in the **Ports** table above
- Create: `src/HubCore/HubCore.csproj` (IsPackable true; references `HubCore.Abstractions`, `HubCore.Chatwoot`, AgentCore per the local switch), `tests/HubCore.Tests/HubCore.Tests.csproj`
- Create: `src/HubCore/Callers/ClaimsCallerReader.cs`
- Create: `src/HubCore/Builder/IHubCoreBuilder.cs`, `HubCoreServiceCollectionExtensions.cs` (`AddHubCore`, the `Use<Port><T>()` methods), `HubCorePortCheck.cs` (the fail-fast startup check), `HubCoreEndpointRouteBuilderExtensions.cs` (`MapHubCore`)
- Create: `tests/HubCore.TestKit/Fakes/` — `FakeCallerReader`, `FakePersonDirectory`, `FakeEntryAgentPicker`, `InMemoryLinkedUserStore`, `FakePhoneSystem` (copy `tests/SpiritAI.Tests/Calls/FakePhoneSystem.cs`), `FakeAuth` (a test auth handler that signs in a fixed Person or Visitor; replaces `NeonAuthTestKit`)
- Create: `src/HubCore/HubRoutes.cs` — route constants copied from `Hosting/AgentCoreExtensions.cs` (`ChatResponsesPattern`, `ChatAgUiPattern`, `RouteOf`), `"/v1/threads"`, `"/agui/threads/"`
- Test: `tests/HubCore.Tests/Ports/ClaimsCallerReaderTests.cs` — copy the cases of `Threads/CallerPrincipalTests` that read claims, with the Neon scheme replaced by `FakeAuth`

**Interfaces:**
- Produces: the Ports table, exactly; `IHubCoreBuilder` (`IServiceCollection Services`, `IConfiguration Configuration`, internal list of required ports per feature); `AddHubCore`, `Use<Port><T>()`, `MapHubCore()`. Later tasks add their `.AddX()` method to the builder and their routes to `MapHubCore`.

- [ ] Write the port types, the default caller reader, the builder, and the port check.
- [ ] Test the port check: a feature that needs `IPersonDirectory` with none registered → host start throws with the message from **Production conventions**; registered → starts.
- [ ] Run tests: pass. Commit `feat(core): ports and builder`.

### Task 7: Hosting helpers

**Files:**
- Copy: `src/SpiritAI/Hosting/ProxyHeaderExtensions.cs`, `ProxyHeaderOptions.cs`, `OpenApiExtensions.cs`, `WidgetCspExtensions.cs`, `src/SpiritAI/Caching/CacheExtensions.cs`, `HybridCacheReads.cs` → `src/HubCore/Hosting/`, `src/HubCore/Caching/`
- Tests: `Hosting/ProxyHeaderTests`

**Interfaces:**
- Produces: `IHubCoreBuilder.AddCache()` (was `AddSpiritCache`), `AddHubOpenApi` (was `AddSpiritOpenApi`), `AddProxyHeaders`/`UseProxyHeaders`, `UseWidgetFrameAncestors`.

- [ ] `ProxyHeaderOptions` client-IP header: no default (today `Fly-Client-IP`); the Implementation sets it. Widget CSP path `"/chat"` becomes an option.
- [ ] Run tests: pass. Commit `feat(core): hosting helpers`.

### Task 8: Threads

**Files:**
- Copy: `src/SpiritAI/Threads/TurnConversation.cs`, `ThreadOwnership.cs`, `ThreadContracts.cs`, `ThreadEndpoints.cs`, `ThreadOwnerHook.cs`, `ThreadSessions.cs` → `src/HubCore/Threads/` (`CallerPrincipal.cs` is replaced by `ICallerReader`)
- Tests: `Threads/ThreadEndpointTests`, `ThreadSessionTests`, `ThreadOwnerHookTests`, helpers `ThreadTestHost`, `ThreadWorld`, `ThreadCaller`, `SpellingTitler`, and `tests/SpiritAI.Tests/Blobs/InMemoryBlobStore.cs`

**Interfaces:**
- Consumes: `ICallerReader`, `HubRoutes`, `IEntryAgentPicker` (only in `ThreadOwnerHookTests`, via `FakeEntryAgentPicker`).
- Produces: `IHubCoreBuilder.AddThreads()` (requires `ICallerReader`), its routes in `MapHubCore`, `UseThreadSessions`, `ThreadOwnerHook`.

- [ ] Swap `NeonAuthTestKit` for `FakeAuth` in the test host; swap `FixedAccess`/`AgentEntryHook`/`Permission.ChatAgentStaff` in `ThreadOwnerHookTests` for `FakeEntryAgentPicker` + `EntryAgentHook` (Task 11 — until then keep that one test file out and add it in Task 11).
- [ ] Add Review Focus 3: a Visitor principal and no principal on `GET /v1/threads` → 401.
- [ ] Run tests: pass. Commit `feat(core): threads`.

### Task 9: Public chat (widget backend)

**Files:**
- Copy: `src/SpiritAI/PublicChat/PublicChatOptions.cs`, `VisitorPrincipal.cs`, `WidgetSettings.cs`, `WidgetSettingsEndpointRouteBuilderExtensions.cs`, `PublicChatExtensions.cs` (without `WidgetTranscriptSweeper` registration) → `src/HubCore/PublicChat/`
- Copy: `src/SpiritAI/Handoffs/Model/VisitorPhone.cs`
- Tests: `PublicChat/PublicChatEntryTests`, `PublicChatLimitTests`, `VisitorCaller.cs`

**Interfaces:**
- Produces: `IHubCoreBuilder.AddPublicChat()`, its routes (public chat + widget settings) in `MapHubCore`, `PublicChatOptions.VisitorHeader` (default `"X-Hub-Visitor"`), `PublicChatOptions.Entry` (the AgentCore entry for Visitors; replaces `AgentCoreExtensions.Entry`), `VisitorPhone.DefaultRegion` as an option (default `"US"`).

- [ ] Cut `PublicChatExtensions.cs:10,153` (`AgentCoreExtensions.Entry`) → `PublicChatOptions.Entry`.
- [ ] Add Review Focus 1: with `VisitorHeader = "X-Spirit-Visitor"`, a request carrying that header resolves to the same Visitor id as before.
- [ ] Run tests: pass. Name check (the literal `X-Spirit-Visitor` is allowed only inside that one test's data — use a neutral literal like `X-Old-Visitor` instead so the grep stays clean). Commit `feat(core): public chat`.

### Task 10: Chatwoot turn and Hub-side Chatwoot logic

**Files:**
- Copy: `src/SpiritAI/Chatwoot/ChatwootCatchUp.cs`, `ChatwootAnswer.cs`, `ChannelNote.cs`, `StaffPhaseNote.cs`, `ChatwootBookmark.cs`, `ChatwootIds.cs`, `ChatwootTurn.cs`, `ChatwootTurnDoor.cs`, `ChatwootTurnMiddleware.cs`, `OpenUi*.cs`, `MarkdownText.cs`, `openui-params.json` → `src/HubCore/Desk/`
- Tests: `Chatwoot/ChatwootIdsTests`, `ChatwootBookmarkTests`, `OpenUiMarkdownTests`, `ChatwootTurnMiddlewareTests`, `ChatwootCatchUpTests`

**Interfaces:**
- Consumes: `ChatwootClient`, `VisitorPrincipal`, `TurnConversation`.
- Also build: `src/HubCore/Desk/` Hub rules over the SDK, per `docs/superpowers/sdd/plan/chatwoot-sdk-map.md` (channel stamp, lines, notes and markers, staff name, hand to staff), with the old Hub-rule tests the map lists.
- Produces: `IHubCoreBuilder.AddDesk()` (registers catch-up, answer and the Desk rules; calls `AddChatwootClient`), `UseChatwootTurn(app, pattern)`.

- [ ] Embedded resource: set `LogicalName` to `HubCore.Desk.openui-params.json` and update `OpenUiParams.cs:10`.
- [ ] `ChatwootCatchUpTests` uses `PostgresFixture`: check what it stores; if only AgentCore conversations, run it against AgentCore's in-memory conversation store; if that is not possible, keep it in Spirit and note it in the chunk report.
- [ ] Run tests: pass. Commit `feat(core): Desk turn and catch-up`.

---

## Chunk 3 — Agent tools, phone, Launcher

### Task 11: Agent tools, hooks, and AgentCore wiring

**Files:**
- Copy: `src/SpiritAI/Handoffs/Bot/*` → `src/HubCore/Handoffs/Bot/`; `src/SpiritAI/Calls/` except `GoTo`-touching files → `src/HubCore/Calls/` (`IPhoneSystem.cs` already moved in Task 6); `Calls/ChatwootPhoneHook.cs`
- Create: `src/HubCore/Agents/EntryAgentHook.cs` (an `AgentHook` whose `BeforeEntryAsync` leaves the gate alone when `gate.RequestedEntry` is set, else asks `IEntryAgentPicker` and calls `gate.Choose` when non-null — same logic as `Access/AgentEntryHook.cs` without permissions)
- Create: `src/HubCore/Agents/HubAgentCoreExtensions.cs` — `UseHubTools()` binds RequestHuman, BusinessHours, KnownContact, CheckContact, ListTeams, ListContactFields, EndCall, TransferToStaff (copy the bindings and `InScopeAsync` from `Hosting/AgentCoreExtensions.cs:125-174`, without `ParseSerial`); `UseHubHooks()` adds `EntryAgentHook`, `ThreadOwnerHook`, `ChatwootPhoneHook` in that order
- Tests: `Handoffs/Bot/*`, `Calls/*` (9 files), `ThreadOwnerHookTests` (held back from Task 8), new `Agents/EntryAgentHookTests`

**Interfaces:**
- Consumes: `IEntryAgentPicker`, `IPhoneSystem`, `ChatwootClient`.
- Produces: `UseHubTools()`, `UseHubHooks()`, `IHubCoreBuilder.AddPhone()` (was `AddPhoneCalls`, section `"PhoneTransfer"`, requires `IPhoneSystem`), `IHubCoreBuilder.AddHandoffs()` (section `"Callback"`). `Knowledge/IdentifierCodeAnalyzer`, `Lookup/*`, `ParseSerial` stay in Spirit.

- [ ] Cache keys `"spirit:chatwoot:*"` → `"hub:desk:*"`.
- [ ] `CallbackQueue` becomes `CallbackOptions.Label` (default `"callback"`) and `CallbackOptions.PhoneField` (default `"callback_phone"`) — owner choice A, 2026-10-14. Tags and phone-contact rules the tools use come from the map.
- [ ] Review Focus 4: picker returns null → gate left alone; `RequestedEntry` set → picker never called.
- [ ] Run tests: pass. Commit `feat(core): agent tools and hooks`.

### Task 12: Phone call events — ring alert and "callback called"

**Files:**
- Copy: `src/SpiritAI/Handoffs/Callback/CallRingAlert.cs`, `CallbackCalled.cs`, `CallRingNote.cs` → `src/HubCore/Handoffs/Callback/`
- Create: `src/HubCore/Handoffs/Callback/DeskStaff.cs` — replaces `CallStaff.cs`: line id → `IPhoneSystem.FindLineOwnerEmailAsync` → `IPersonDirectory.FindByEmailAsync` → `ILinkedUserStore.GetAsync(person, "desk")` where `Ready` → `ChatwootAgent(int.Parse(ExternalId), Name, Email)` or null
- Tests: `Handoffs/Callback/CallRingAlertTests`, `CallbackCalledTests` rewritten on fakes (no `PostgresFixture`, no `DeskStaffSeed`, no GoTo payloads — build `PhoneCall` records in the test from the values the GoTo payloads carry)

**Interfaces:**
- Consumes: `IPhoneCallHandler`, `PhoneCall`, `PhoneLine`, `IPhoneSystem`, `IPersonDirectory`, `ILinkedUserStore`.
- Produces: `CallRingAlert : IPhoneCallHandler`, `CallbackCalled : IPhoneCallHandler`, registered by `AddHandoffs()` when `AddPhone()` is also on; `AddHandoffs()` then requires `IPersonDirectory` and `ILinkedUserStore`.

- [ ] Map each `GoToCall`/`GoToCallLine` field the two handlers read onto `PhoneCall`/`PhoneLine`; adjust the records in `Ports/` if a field is missing.
- [ ] Cache keys `"goto:rang:*"`, `"goto:calledback:*"` → `"hub:phone:rang:*"`, `"hub:phone:calledback:*"`.
- [ ] Review Focus 5: line with no owner email, owner with no `PersonCard`, Person with no ready Desk link → note posted with no mention, no throw.
- [ ] Run tests: pass. Commit `feat(core): phone call events`.

### Task 13: Launcher backend and Desk/CRM provisioning (Opus)

**Files:**
- Copy: `src/SpiritAI/Hub/HubEndpoints.cs`, `HubHostExtensions.cs`, `HubOptions.cs`, `HubApps.cs`, `HubAppList.cs`, `HubTile.cs`, `HubSignIn.cs`, `LinkState.cs`, `LinkPerson.cs`, `HubServiceCollectionExtensions.cs` → `src/HubCore/Launcher/` (`LinkedUser.cs` is now the port record)
- Create: `src/HubCore/Launcher/IHubAppSignIn.cs` — `string App`, `Task<Uri?> SignInUrlAsync(LinkedUser, CancellationToken)`; a Desk implementation using `DeskUsers.SignInLinkAsync`
- Create: `src/HubCore/Launcher/LauncherTile.cs` extension point — `ILauncherTiles` with `ValueTask<IReadOnlyList<HubTile>> ListAsync(ClaimsPrincipal, CancellationToken)` so the Implementation adds its own tiles (Spirit: Settings)
- Create: `src/HubCore/Launcher/CrmAppSignIn.cs` — the `crm` `IHubAppSignIn` over `TwentyHubClient.SignIn.CreateUrl`; `IHubCoreBuilder.AddCrmSignIn()` registers it and calls `AddTwentyHubClient` (so `HubCore` references `HubCore.Twenty.SignIn`). CRM user create/delete goes through `TwentyHubClient.Users`; the caller splits a full name into first/last (the SDK no longer does); `TwentyApiException` with 409 = last admin replaces `CrmRefusedException`/`CrmUnavailableException`. The CRM browser address comes from `TwentyHubOptions.PublicUrl`; `HubOptions.CrmUrl` is used only when the add-on is off (plain-link tile).
- Tests: `Hub/HubEndpointsTests`, `HubHostTests`, `LinkPersonTests` on fakes

**Interfaces:**
- Consumes: `ICallerReader`, `IEntryAgentPicker`, `ILinkedUserStore`, `IPersonDirectory`, `DeskUsers`, `IHubAppSignIn`.
- Produces: `IHubCoreBuilder.AddLauncher()` (section `"Hub"`: `Host`, `DeskUrl`, `CrmUrl`, `ChatPath`, `HubPagePath`, `ChatTitle`; requires `ICallerReader`, `IEntryAgentPicker`, `ILinkedUserStore`, `IPersonDirectory`), its routes in `MapHubCore`, `UseHubHost`, `MapHubPage`; `.UseLauncherTiles<T>()` for the Implementation's own tiles; `LinkPerson.RunAsync(string personId, string app, ct)`, `LinkPerson.RejoinDeskAsync(string personId, ct)` — these are the "make this Person a Desk/CRM user" calls Spirit's Settings uses.

- [ ] Cut `Permissions.AgentOf` (`HubEndpoints.cs:69`) → chat tile shows when `IEntryAgentPicker.PickAsync` is non-null.
- [ ] Cut the Settings tile (`HubEndpoints.cs:84-86`) → leave it to `ILauncherTiles`.
- [ ] Desk user provisioning (`DeskUsers` in SpiritAI) is rebuilt here over `client.Platform.*` and `client.Agents`/inbox members, per the map.
- [ ] Cut `SpiritDbContext` → `ILinkedUserStore`; the Npgsql unique-violation branch → `LinkResult.TakenByAnotherPerson`.
- [ ] Cut the neon_auth SQL in `LinkPerson.cs:155` → `IPersonDirectory.FindAsync`.
- [ ] Tile title `"Spirit AI"` and paths `/chat/`, `/chat/hub.html`, `/chat/settings.html` → `HubOptions` (`ChatTitle`, `ChatPath`, `HubPagePath`).
- [ ] CRM tile with no `IHubAppSignIn` for `crm`: tile listed with `OpensInNewTab = true` and the plain `CrmUrl`; `POST /v1/hub/crm/sign-in` → 404 (Review Focus 2).
- [ ] Review Focus 3 for `/v1/hub/apps`: Visitor and anonymous → 401.
- [ ] Person ids become `string` (SpiritAI uses `Guid`; Spirit's adapters convert).
- [ ] Run tests: pass. Run the name check. Commit `feat(core): Launcher and Desk/CRM linking`.

---

## Chunk 4 — Web package `@lateef-khan/hub-core-web`

### Task 14: Package skeleton, auth provider, theme

**Files:**
- Create: `web/package.json` (name `@lateef-khan/hub-core-web`, `publishConfig.registry https://npm.pkg.github.com`, deps copied from `src/web/package.json` minus `@neondatabase/auth`), `web/vite.config.ts` (library mode, entry `src/index.ts`, React/ReactDOM external, Vitest config copied incl. happy-dom and `src/test/setup.ts`), `web/tsconfig*.json`, `web/eslint.config.js`, `.prettierrc`
- Create: `web/src/auth/HubAuthProvider.tsx` — context with `fetch(input, init)` (adds the token), `caller: { id, name, email } | null`, `signOut(): Promise<void>`, `loginUrl(returnTo)`; hook `useHubAuth()`
- Create: `web/src/theme.css` — the CSS variables the parts read (copy the token block from `src/web/src/index.css`, no Spirit colour values: neutral defaults)
- Copy: `src/web/src/test/setup.ts`, `agui.ts`, `query.tsx`
- Modify: `.github/workflows/ci.yml` — web job: `npm ci`, `format:check`, `lint`, `test`, `build`

**Interfaces:**
- Produces: `HubAuthProvider`, `useHubAuth`, `theme.css`. All later web tasks use `useHubAuth().fetch` wherever SpiritAI used `authFetch`.

- [ ] `npm run build && npm test` in `web/`: pass. Commit `feat(web): package skeleton and auth provider`.

### Task 15: Shared lib, components, threads, chat, handoff

**Files:**
- Copy: `src/web/src/lib/*` (agui, chatwoot + payloads, history, apiClient, fileRefs, sandboxLinks, openUiProgram, utils), `src/web/src/components/*` (assistant-ui, ui, PendingButton), `src/web/src/hooks/*`, `src/web/src/features/threads/*`, `features/chat/*`, `features/handoff/*` → `web/src/...`
- Tests: all their `*.test.ts(x)` files

**Interfaces:**
- Consumes: `useHubAuth`.
- Produces: exports from `web/src/index.ts`: `ChatApp` (what `App.tsx` renders today, minus `AuthGate`), thread list parts, `AgentCoreSidebar`.

- [ ] Cut `authFetch` imports (`AgentCoreThreadListAdapter.ts:9`, `AgUiThreadRuntime.ts:12`, `useThreadListOlderMessages.ts:3`) → `useHubAuth().fetch`.
- [ ] Rename `spirit-chat-library.tsx` → `hub-chat-library.tsx`, `spiritChatLibrary` → `hubChatLibrary`, id `"spirit-chat"` → `"hub-chat"`; the assistant name `"Spirit"` (`thread.tsx:349`, `speaker.tsx:54`) → prop `assistantName`; `spiritConversationId` → `hubConversationId`.
- [ ] Run tests: pass. Run the name check. Commit `feat(web): chat, threads, handoff`.

### Task 16: Widget

**Files:**
- Copy: `src/web/src/features/widget/*` except `WidgetWelcome.tsx` → `web/src/widget/`
- Create: `web/src/widget/WidgetApp.tsx` — props `welcome: ReactNode`, `visitorKey` (default `"hub.visitor"`), `visitorHeader` (default `"X-Hub-Visitor"`)
- Tests: the 5 widget test files

- [ ] Cut `visitorIdentity.ts:14,16` constants → the props.
- [ ] Review Focus 1 (web): with `visitorKey="old.visitor"` and a value already in storage, the widget sends that id.
- [ ] Run tests: pass. Commit `feat(web): widget`.

### Task 17: Launcher UI

**Files:**
- Copy: `src/web/src/features/hub/*` → `web/src/launcher/`
- Tests: the 2 hub test files

**Interfaces:**
- Produces: `LauncherApp` with props `title`, `adminHint: ReactNode`, `signOutPath` (default `"/hub/sign-out"`), `deskHintKey` (default `"hub-launcher-desk-hint-seen"`).

- [ ] Cut `HubPage.tsx:26-27` (`useSession`, `useMe`), `useHubFrames.ts:13-14` (`authClient`, `loginUrlWithReturnTo`) → `useHubAuth()`.
- [ ] `"Spirit Hub"`, `"Ask a Spirit admin…"` → props. `/spirit/sign-out` (`useHubFrames.ts:154`) → `signOutPath`.
- [ ] Move `isHubAppId` to an export so Spirit's login page can import it from the package.
- [ ] Run tests: pass. Run the name check. Commit `feat(web): Launcher`.

### Task 18: Hub Core OpenAPI document and generated client

**Files:**
- Create: `tests/HubCore.Tests/OpenApi/OpenApiDocumentTests.cs` — boots a test host with `AddHubCore(...).AddLauncher().AddThreads().AddPublicChat()`, `MapHubCore()` and the fakes, writes `web/openapi/hub.json` (same pattern as SpiritAI's `OpenApiDocumentTests.cs:52`)
- Create: `web/openapi-ts.config.ts` reading `openapi/hub.json`, output `src/api` (gitignored), runtime config uses `useHubAuth().fetch`
- Modify: `web/src/lib/chatwoot/settings.ts`, `threadsApi.ts`, Launcher hooks → the generated client

- [ ] Run the .NET test (writes the file), then `npm test` in `web/`: pass. Commit `feat: Hub Core API document and client`.

---

## Chunk 5 — Packaging

### Task 19: Pack and publish

**Files:**
- Create: `.github/workflows/release.yml` — on tag `v*`: build, test, `dotnet pack` (`HubCore.Abstractions`, `HubCore`, `HubCore.Chatwoot`, `HubCore.Twenty.SignIn`; assert 4 nupkg), push to `https://nuget.pkg.github.com/lateef-khan/index.json` with `GITHUB_TOKEN` (`packages: write`); `npm publish` from `web/` to `https://npm.pkg.github.com`
- Modify: `README.md` — how an Implementation consumes Hub Core: local `../hub-core` switch (`UseLocalHubCore`, `HubCoreRoot`, same as AgentCore), `nuget.config` with the GitHub feed + a read token, `.npmrc` with `@lateef-khan:registry=https://npm.pkg.github.com`, the ports to fill, the Desk image README.

- [ ] Dry run: `dotnet pack -o artifacts` locally → 4 nupkg; `npm pack` in `web/` → 1 tgz. Commit `chore: release workflow`. Do not push a tag without the owner.

---

## Chunk 6 — Spirit switch branch (START ONLY WHEN THE OWNER SAYS SO)

### Task 20: SpiritAI uses Hub Core, locally

**Files (SpiritAI, branch `feat/hub-core`):**
- Modify: `Directory.Build.props` (`UseLocalHubCore`, `HubCoreRoot`), `src/SpiritAI/SpiritAI.csproj` (project or package refs), `Program.cs` (`AddHubCore(...)` builder + `MapHubCore()`), `Hosting/AgentCoreExtensions.cs` (`UseHubTools`, keep `ParseSerial` + analyzer; drop Spirit's own `MapAgentCoreHost`, `UseChatwootTurn`, `UseThreadSessions` — `MapHubCore()` and `AddThreads()` now do them)
- Create: Spirit adapters (reference `HubCore.Abstractions`) — `NeonPersonDirectory : IPersonDirectory`, `PermissionEntryAgentPicker : IEntryAgentPicker`, `EfLinkedUserStore : ILinkedUserStore`, `GoToPhoneSystem` gains `FindLineOwnerEmailAsync`, GoTo event reader calls `IPhoneCallHandler`, `SettingsLauncherTiles : ILauncherTiles`
- Delete: the copied SpiritAI files; their tests now live in hub-core
- Modify: `src/web` → depends on `@lateef-khan/hub-core-web` (`file:../../../hub-core/web` locally), keeps login, settings, `WidgetWelcome`, brand colours, sets `visitorKey="spirit.visitor"`, `visitorHeader="X-Spirit-Visitor"`
- Modify: `chatwoot/` image → uses `desk-image/` files, `HUB_*` env names; `secrets/*.env` names; `CONTEXT.md` (Hub = whole product, Launcher = tile window)
- Twenty fork (`/mnt/HDD/Projects/twenty`, branch `custom`): rename `/auth/spirit*` → `/auth/hub*`, `/spirit/sign-out` → `/hub/sign-out`, `SPIRIT_HUB_*` → `HUB_*`; new `-custom.N` image

- [ ] Cutover checklist (found during the Hub Core build):
  - config: `RealTime__Redis` → `Cache__Redis`; set the proxy client-IP header (no default now); `Chatwoot:InboxIdentifier` → `Desk:InboxIdentifier`; `Chatwoot:InboxId` → `Desk:InboxId`; one Chatwoot section per identity (`Chatwoot:Bot`, `:Service`, `:Admin`, `:Platform`), each with its own token.
  - Settings: link failures are now `ChatwootApiException` / `TwentyApiException` (was `CrmUnavailableException`); map CRM 409 to the old "last admin" refusal; CRM delete via `TwentyHubClient.Users.DeleteAsync`; Desk leave-account (ban, removal) via the `DeskIdentities.Platform` client; settings page listed in `HubOptions.HubOnlyPages`.
  - `EfLinkedUserStore`: a foreign key to the Person (closes the rejoin race after a ban).
  - Spirit keeps the call log and its note-check / `Fresh` rules; the GoTo client opens a DI scope per call event.
  - `AddPublicChat()` is used with `AddDesk()` (the Visitor ownership check lives in the Desk turn).
- [ ] `dotnet build` and `dotnet test` in SpiritAI: pass.
- [ ] `just spirit run`; sign in; open the Launcher, Desk, CRM, chat, widget; resume an old widget chat; sign out. Owner checks it.
- [ ] Owner decides release.
