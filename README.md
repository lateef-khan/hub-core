# Hub Core

Hub Core is the part of the Hub that is the same for every company: the public chat,
the thread list, the links to the Desk and the Linked apps, and the handoff from an Agent to staff or to a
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
| `HubCore.EntityFrameworkCore` | Optional: a Linked user store on Entity Framework Core, in the Implementation's own `DbContext` and schema (see [Linked users in a database](#linked-users-in-a-database)) |
| `HubCore.Frappe` | Client SDK for a Frappe site, such as ERPNext or Frappe CRM |
| `HubCore.Twenty.SignIn` | Client SDK for the CRM sign-in add-on of the Twenty fork (users only) |
| `HubCore.TestKit` | Test helpers: a fake of each port, a fake sign-in, and stand-ins for the wire, the clock, the logger, the cache and the models |
| `@lateef-khan/hub-core-web` | The Hub web components (npm) |
| `hub-agents` (image) | One image on GHCR with the one Rust program, `hub-agents` (commands `serve`, `setup`, `health`): web chat, phone, knowledge search, the call log and staff sign-in side by side; built from [rust/](rust/README.md) |
| `rust/crates/*` | The Rust workspace: the `hub-settings` helper, the Chatwoot, Open WebUI and GoTo SDK crates, and the programs (not published; see [rust/README.md](rust/README.md)) |

The seven NuGet packages and the npm package share one version, taken from the release tag
(`v0.1.0` gives `0.1.0`). So do two files-only images on GHCR: `hub-desk`, the Hub files for the
company's Chatwoot image, and `hub-erp`, the `hub_erp` Frappe app for its ERPNext image. So does the
ops kit, the server tooling a company copies from `template/` with copier (see [The ops kit](#the-ops-kit)).
Pushing a tag runs `.github/workflows/release.yml`.

## Develop Hub Core

```
dotnet build HubCore.slnx
dotnet test HubCore.slnx
```

`dotnet build` uses the AgentCore checkout at `../AgentCore`. Pass `-p:UseLocalAgentCore=false` to
build against the published `AgentCore.Hosting` package, as CI does. The build fails on any warning.
`HubCore.Dev.slnx` is the same solution plus the AgentCore projects, for editing both in one IDE;
CI cannot use it. Pack with `-p:UseLocalAgentCore=false`: a local-mode pack depends on the checkout
at `../AgentCore`, not on the published package.

To check an ERPNext change in a live site of your own, see [erp-app/test-site](erp-app/test-site/README.md): one ready-made starter snapshot, copied into a separate site per branch in a few minutes.

The web package is in `web/` (see [web/README.md](web/README.md)). The ops kit's test is
`tests/ops-kit/self-test.sh`; it needs copier, just, docker, shellcheck and jq.

## Use Hub Core in an Implementation

### Locally, next to the Implementation

Check this repo out beside the Implementation (`../hub-core`) so an edit here shows up there with
no pack. In the Implementation's `Directory.Build.props`:

```xml
<PropertyGroup>
  <UseLocalHubCore Condition="'$(UseLocalHubCore)' == ''">true</UseLocalHubCore>
  <HubCoreRoot Condition="'$(HubCoreRoot)' == ''">$(MSBuildThisFileDirectory)../hub-core</HubCoreRoot>
</PropertyGroup>
```

and in the host `.csproj`:

```xml
<ItemGroup Condition="'$(UseLocalHubCore)' == 'true'">
  <ProjectReference Include="$(HubCoreRoot)/src/HubCore/HubCore.csproj" />
</ItemGroup>
<ItemGroup Condition="'$(UseLocalHubCore)' != 'true'">
  <PackageReference Include="HubCore" Version="0.5.0" />
</ItemGroup>
```

Build with `-p:UseLocalHubCore=false` to build against the packages, as the Implementation's CI
does. A library that implements a port needs only `HubCore.Abstractions` (same two item groups,
with its own project).

For the web package, point at the checkout: `"@lateef-khan/hub-core-web": "file:../../../hub-core/web"`.
A `file:` link resolves the package's peers from `hub-core/web/node_modules`, which gives the page two
copies of React and of the contexts. Set `resolve.dedupe` in the web app's Vite config to `react`,
`react-dom`, `@tanstack/react-query`, and the `@assistant-ui/*` packages.

### From the private feeds

The packages live on GitHub Packages under the `lateef-khan` account. Reading them needs a classic
personal access token with `read:packages`. One such token reads every Hub Core artifact: the NuGet
packages, the npm package, and the `hub-desk` and `hub-erp` files images on GHCR (see
[The Desk image](#the-desk-image) and [The ERP app](#the-erp-app)).
A consuming repository can keep it as a secret, so nobody has to grant that repository access to each
package by hand. (A workflow's built-in `GITHUB_TOKEN` also works, but only after the owner gives the
repository access to each package.) Keep the token in an environment variable, never in the file.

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
//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}
legacy-peer-deps=true
```

`legacy-peer-deps` is needed because of a zustand peer range, explained in the
[web README](web/README.md#install).

### Wire it up

Hub Core sits on AgentCore: register AgentCore's services as the AgentCore README describes, but
let Hub Core map the chat. A host with Desk linking, the staff chat, and the public widget:

```csharp
using AgentCore.Hosting;
using HubCore;

var builder = WebApplication.CreateBuilder(args);

builder.AddAgentCoreHost(options =>
{
    // ... your document, models, and adapters
});

builder.Services
    .AddHubCore(builder.Configuration)
    .UsePersonDirectory<MyPersonDirectory>()
    .UseEntryAgentPicker<MyEntryAgentPicker>()
    .UseLinkedUserStore<MyLinkedUserStore>()
    .AddCache()
    .AddDeskLinking()   // the Desk users, and the route that opens the Desk
    .AddThreads()       // the staff chat and its thread list
    .AddPublicChat();   // adds the Desk too: the widget's turns go through it

// ... your sign-in

var app = builder.Build();

app.UseRateLimiter();
// ... your token check (UseAuthentication, UseAuthorization)
app.UseStaticFiles();
app.MapHubCore();          // every feature's routes, the staff chat included
app.MapGet("/health", () => "ok");
app.Run();
```

`MapHubCore` maps the staff chat on `HubRoutes.ChatAgUiPattern` (`/v1/chat/agui`, where the web
chat posts) and `HubRoutes.ChatResponsesPattern` (`/v1/chat/responses`). Neither names an entry, so
the entry Agent picker chooses the Agent for each Person, and a Person can reach only their own
threads on both. Do not call AgentCore's `MapAgentCoreHost`, `MapAgUi`, or `MapResponses`: they map
another chat route that names its entry in the URL, where any Person could run any entry and
continue another Person's thread. The host stops at startup if one is mapped. Map AgentCore's other
routes one by one.

`AddPhone` brings the call route with it. `MapHubCore` maps AgentCore's call route on
`HubRoutes.PhoneCallPattern` (`/v1/{entry}/call`, so `/v1/phone/call` for the entry `phone`), and Hub
Core turns on WebSockets for the app, so the host calls neither `app.MapCall()` nor
`app.UseWebSockets()`. The route checks its caller with AgentCore's own call scheme, not your
sign-in, so a guard you put on `/v1` must leave it to that scheme; a guard that answers 401 first
makes the Phone System's webhook fail. A host that also calls `app.MapCall()` on the same address stops
at startup, as it does for the chat routes; one on another address starts, and is its own route.
Hub Core turns WebSockets on ahead of your pipeline, only for hosts that add `AddPhone`; calling
`app.UseWebSockets()` yourself as well does no harm. Needs `AddAgentCore` in the host.

`AddPublicChat` adds the Desk (so do `AddHandoffs` and `AddPhone`), so every public turn goes
through the Desk turn on the public route, whatever `PublicChat:Pattern` and `PublicChat:Entry`
say. The host then needs the Desk settings (`Chatwoot:*` and `Desk:InboxIdentifier`, under
Configuration below), or it stops at startup. There is nothing to put in the pipeline for it.

With `AddHandoffs` or `AddPhone`, the Agent's tools are bound where the options are not yet built, so
they take the container:

```csharp
using AgentCore.AspNetCore.DependencyInjection;

builder.Services.AddOptions<AgentCoreOptions>()
    .Configure<IServiceProvider>((options, services) => options.UseHubTools(services));
```

`AddPublicChat` sets ASP.NET's `RateLimiterOptions.GlobalLimiter`. A host that sets its own global
limiter replaces it, or is replaced by it, whichever is configured last.

Features, each one a call on the builder:

| Call | Adds |
|---|---|
| `AddDeskLinking()` | `GET /v1/hub/{app}/open` (see Linked apps below), the Desk sign-in, the Desk handoff alerts, and `LinkPerson` for the Desk and the Linked apps |
| `AddErpSignIn()` | Signs Persons in through an ERP on Frappe, and reads the ERP's users (see ERP sign-in below): `/signin`, `/signout`, `ErpUsers`, `ErpAccessReader`, `ErpPersonDirectory`; the host adds `app.UseErpSignInOnApi()` |
| `AddErpAccess<TPermission>(options)` | The access model on top of the ERP sign-in (see Access below): the Permissions an ERP user's roles give, as claims; one policy per Permission; `GET /v1/me`; and the entry Agent picker that runs the strongest Agent a Person holds |
| `AddErpDeskSweep(role)` | Every five minutes, takes the Desk user of a Person whose ERP user is off, missing, or without the role out of the Chatwoot account (see ERP sign-in below) |
| `AddThreads()` | The staff chat (`/v1/chat/agui`, `/v1/chat/responses`), the thread list (`/v1/threads`), and the owner checks on them; with an `IAnswerFeedbackStore`, the thumbs routes too (see [Answer feedback](#answer-feedback)) |
| `AddPublicChat()` | The Visitor's AG-UI route and the widget settings, and the Desk (it needs the Desk settings) |
| `AddDesk()` | The Desk clients, and the Desk turn on the public route (`AddPublicChat` and the features below add it) |
| `AddHandoffs()` | The tools that hand a chat to staff (bind them with `options.UseHubTools(services)`, shown above) |
| `AddPhone()` | The phone call on a Desk thread, the transfer to staff, the call route (`/v1/{entry}/call`), and WebSockets for the app |
| `AddCache()` | A `HybridCache` (in memory; Redis when `Cache:Redis` is set). `AddHandoffs` adds it, since it tells a repeated ring or answer apart through it |
| `AddProxyHeaders()` / `AddHubOpenApi()` | Optional: forwarded headers (and `app.UseProxyHeaders()` in the pipeline); the OpenAPI document of the routes |

If a feature's port is missing, the app stops at startup with
`Hub Core: <feature> needs <port>. Call builder.Use<Port><T>().`

## Handoffs: the Chat inbox and the Phone inbox

The Desk has two API inboxes, both with the Agent's bot connected, so a new conversation starts
`pending` (the Agent's). **Chat** holds the Visitor's widget chat (`Desk:InboxIdentifier` is its public
identifier, `Desk:InboxId` its number). **Phone** holds the AI phone calls, with their transcript and
the Phone System's call data (`Desk:PhoneInboxId` is its number). A Desk user Desk linking makes joins
both. Nobody calls back, and nothing is labelled: staff find a handed-off conversation in the
inbox's **Unassigned** list, take it, and type.

**Chat, `request_human(teamId, contactFields, summary)`.** In this order: the team is set, when one
fits; the contact fields the chat answered are saved; the bot opens the conversation (Chatwoot's bot
handoff, which tells every inbox member who has push for "a new conversation" on); the private note
`Handoff — web chat` and the summary is posted, now that the conversation is open, so it sounds on a
Desk tab. The answer to the model says a person from the team will reply in the chat, with the
conversation's code, and when the office opens if it is closed. Anyone in the inbox can take the chat.

**Phone, `transfer_to_staff(department, summary)`.** The line and the office hours are checked first.
When there is no line for the department or the office is closed, nothing is written and the answer
tells the model to ask the caller to call again in office hours. Otherwise the transfer is asked
for first. When the call cannot take it (the call is ending, or the channel cannot transfer), nothing
is written and staff are not told. When it is scheduled, in this order: the private note
`Handoff — phone, to <department>` and the summary is posted; the team whose name is the
department's is set, if the Desk has one; the bot opens the conversation. The call is transferred
after the model's answer, so all of this is done by then. The ring note (`CallRingAlert`) then finds the open conversation in the Phone inbox, and
when a staff line goes to answered, `CallAnswered` gives the conversation to that member of staff (the
GoTo line owner matched by email to a Person with a ready Desk link), so the Desk tells them it is
theirs. A transfer the Phone System refuses after the Agent has left the call leaves the open,
unassigned conversation and the summary note; there is no call back list. A later call from the same
number reads the newest `Handoff` note as the Agent's brief.

**Alerts.** A Desk user gets no alert for a handoff until they turn alerts on, and Chatwoot has no
setting per inbox. When the Hub links a Desk user, it turns on push for a new conversation, a mention
and an assignment, and a sound for conversations nobody holds (`unassigned`). It reads what the user
already has and keeps it, and it marks the user (`hub_alerts_applied` in their dashboard settings) so it
does it once: a user who turns an alert off later has decided. At every start it does the same for
the account's Desk users linked before, those the Platform App made or adopted. At every start it
also adds each Desk user a Person holds through a ready Desk link to the Chat inbox and the Phone
inbox, so staff linked before there were two inboxes can take a chat; administrators and staff no
Person holds are left alone. A user Chatwoot refuses to change is logged and skipped. The browser's
permission for notifications and the sound stays the user's own click.

## The ports to fill

The Implementation writes one class per port and registers it with `Use<Port><T>()` (scoped by
default; pass `ServiceLifetime.Singleton` for a port that holds no per-request state).

| Port | The Implementation answers | Needed by |
|---|---|---|
| `ICallerReader` | Who is the Caller (`Person` or `Visitor`)? Default `ClaimsCallerReader` reads the `NameIdentifier`, `Email`, and `Name` claims and the Visitor principal | Desk linking, Threads |
| `IPersonDirectory` | The Person's name and email by id or email | Desk linking; Handoffs with Phone |
| `IEntryAgentPicker` | Which AgentCore entry the Caller chats with, or none (the chat is then refused). `AddErpAccess` brings one, so a host that adds it writes none | Threads |
| `ILinkedUserStore` | Reads and writes the Desk and Linked app users linked to a Person. `HubCore.EntityFrameworkCore` brings one (see [Linked users in a database](#linked-users-in-a-database)) | Desk linking; Handoffs with Phone |
| `IPhoneSystem` | Transfer a call, list extensions, find the email of a line's owner | Phone |
| `IPhoneCallHandler` | Not registered by you: your Phone System client calls every registered handler, from a scope per call event | Handoffs with Phone |
| `IAnswerFeedbackStore` | Optional: keeps the thumbs up and down Persons give the Agent's answers, with the question, the answer and the sources it cited (see [Answer feedback](#answer-feedback)). With none, the chat shows no thumbs | none |
| `ILinkedApp` | Optional: one outside app a Person opens signed in (see Linked apps below) | none |

`HubCore.TestKit` has fakes of each port. Reference the package in an Implementation's test project.

### Answer feedback

The chat shows a thumbs up and a thumbs down under each answer of the Agent. A thumbs down opens a short
"What was wrong?" box with quick picks (Wrong answer, Missing info, Wrong part) and a note. Hub Core keeps
no votes: the Implementation fills `IAnswerFeedbackStore` and decides where they go and who reads them.

```csharp
builder.Services.AddHubCore(builder.Configuration)
    .AddThreads()
    .UseAnswerFeedbackStore<MyAnswerFeedbackStore>();
```

The port is optional. With no store registered, `MapHubCore` maps no feedback route and the chat draws no
thumbs. With one, the signed-in Person (never a Visitor) may vote on the answers in their own threads:

| Route | Does |
|---|---|
| `GET /v1/feedback` | Says what a vote may carry (the length limits). The chat shows its thumbs only when this answers |
| `GET /v1/threads/{id}/feedback` | The Person's own votes in the thread, so the chat can show them again |
| `PUT /v1/threads/{id}/feedback/{messageId}` | Saves a vote, in place of the Person's earlier one on that answer |
| `DELETE /v1/threads/{id}/feedback/{messageId}` | Takes the Person's vote back |

`SaveAsync` gets an `AnswerFeedback`: the `Caller`, the thread id, the answer's message id (`turn-{k}-{hash}`:
the turn, which may span several blocks of words, and a hash of the answer's words, so a Try again or an
edit-and-resend answer gets its own vote), the rating, the picked reasons, the note, the question,
the answer's text, and the cited sources (`AnswerSource` title and locator). The question, the answer and the
sources are what the chat sent; Hub Core checks their lengths and that the Person owns the thread, but does
not check them against the thread's stored words. Keep one row per Person, thread and message, so a changed
vote replaces the one before. Hub Core sets no status, ticket link or other workflow column; those are the
Implementation's own.

### Linked users in a database

`ILinkedUserStore` is yours to fill, and `HubCore.EntityFrameworkCore` fills it for an Implementation that
keeps its data with Entity Framework Core. It is optional: no other Hub Core package uses it. You keep the
database, the schema name, the `DbContext` and the migrations (ADR 0005). Hub Core ships none of them.

Map the table into your own model, naming your schema, then register the store on your context:

```csharp
// In your DbContext
protected override void OnModelCreating(ModelBuilder modelBuilder)
    => modelBuilder.ApplyHubCoreLinkedUsers(schema: "myschema");

// In Program.cs, next to AddDbContext<MyDbContext>(...)
builder.Services.AddHubCore(builder.Configuration)
    .UseEfLinkedUserStore<MyDbContext>();
```

Then add a migration of your own (`dotnet ef migrations add LinkedUsers`). It creates `linked_user` with
the columns `user_id`, `app`, `external_id` and `ready`, the key `(user_id, app)`, and a unique index on
`(app, external_id)`. Those are the two rules of the port. If you want a check constraint on `app` or a
foreign key from `user_id` to your user table, add it to that migration. A Person's id must be a GUID; the
store treats any other id as a Person with no Linked user.

## ERP sign-in

An Implementation whose ERP runs on Frappe can make the ERP its front door (ADR 0009): staff sign in to
the ERP, and the Hub takes the ERP's word for who they are. Hub Core never knows which roles mean
which rights (ADR 0002 and 0011); the company gives that as data (see Access below).

```csharp
builder.Services.AddHubCore(builder.Configuration)
    .UsePersonDirectory<ErpPersonDirectory>()
    .AddErpSignIn(options => options.ProtectedPathPrefixes = ["/v1", "/agui"])
    .AddErpDeskSweep("Support Team");

app.UseRouting();
app.UseErpSignInOnApi(ErpAccessClaims.IsBanned);                  // after UseRouting, before UseAuthorization (see Access below)
app.UseAuthorization();
app.MapHubCore();                                                  // maps /signin and /signout too
```

- **Sign-in.** `GET /signin?returnUrl=/path` sends the browser to the ERP's OAuth server (OpenID Connect, code flow,
  always with PKCE, because Frappe does not check the client secret when it trades a code). The ERP sends it back to
  `/signin-erp`, which you register on the ERP's OAuth Client. Frappe signs the ID token HS256 with the client secret
  and publishes no key set, so the secret must be at least 32 characters. The ID token's `sub` is the Person id and
  must be a UUID (the ERP user's `frappe` Social Logins row): a token without one fails the sign-in. The
  `hub_erp` Frappe app gives every ERP user one ([The ERP app](#the-erp-app)). The session is
  the Hub's own cookie, HttpOnly, `SameSite=Lax`, an hour long and sliding (`SessionLifetime`). Set `SecurePolicy` to
  `Always` in production.
- **The guard.** `UseErpSignInOnApi` locks `ProtectedPathPrefixes` (default `/v1`; add the host's own, such as
  AgentCore's), less `OpenPathPrefixes` (default `/v1/public`), endpoints marked `AllowAnonymous`, and endpoints
  that name an authentication scheme of their own. A route that checks its caller itself, such as the phone call
  route `/v1/{entry}/call`, must be open one of those ways. A signed-out page visit or frame goes through the ERP
  and back; a signed-out fetch gets 401. A write without `Sec-Fetch-Site: same-origin` gets 403, because the cookie
  rides on any same-site request. The host says who is banned (the predicate), and `BannedMayCall` lists the paths a
  banned Person may still call.
- **Who the Person is and what they hold.** `ErpUsers` reads an ERP user by Person id through Frappe's REST API, as the
  API user in `ApiKey`/`ApiSecret`. That user needs read on `User` at permission levels 0 and 1; level 1 holds the
  roles. `hub_erp` makes that user and its one role. `ErpAccessReader.ReadAsync(personId)` answers
  `ErpAccess(Banned, Roles)`: banned when the ERP user is off or missing. `AddErpAccess` (see Access below) maps the roles onto the company's Permissions and caches the answer.
  `ErpPersonDirectory` is the `IPersonDirectory` of the ERP's users.
- **Sign-out.** `GET /signout` ends the Hub's session and goes to the ERP; with `?frame=1` it answers 204, for the ERP's
  own sign-out to load in a hidden frame.
- **The Desk sweep.** Turning an ERP user off locks them out of the Hub and of new Desk sign-ins at once, but their Chatwoot user
  stays in the account. `AddErpDeskSweep(role)` runs at start and every `Desk:Sweep:Interval`. For each member of the
  account that a Person holds through a Desk Linked user, it reads their ERP user. When it is off, missing, or no longer
  holds `role`, the Desk user leaves the account (Chatwoot drops their inbox memberships) and the Linked user is not
  ready. Their next Desk open, if the host's `hub:open:desk` policy lets them, puts them back (`LinkPerson`). When the
  ERP or Chatwoot cannot answer, nobody is taken out. Administrators and staff no Person holds are left alone.

## Access

`AddErpAccess<TPermission>` turns an ERP user's roles into the company's Permissions (ADR 0011). The company gives
only its data: its Permissions as an enum, which ERP role gives which, which AgentCore entry each Agent
Permission runs, and the names of its sign-in. Hub Core does the rest.

```csharp
public enum Permission { ChatAdmin, ChatStaff, ChatGuest, DeskAgent }   // strongest first

builder.Services.AddHubCore(builder.Configuration)
    .UsePersonDirectory<ErpPersonDirectory>()
    .AddErpSignIn(options => options.ProtectedPathPrefixes = ["/v1", "/agui"])
    .AddErpAccess<Permission>(options =>
    {
        options.Roles["Chat Admin"] = Permission.ChatAdmin;       // ERP role -> Permission
        options.Roles["Chat Staff"] = Permission.ChatStaff;
        options.Roles["Chat Guest"] = Permission.ChatGuest;
        options.Roles["Support Team"] = Permission.DeskAgent;

        options.Entries[Permission.ChatAdmin] = "admin";          // Permission -> AgentCore entry
        options.Entries[Permission.ChatStaff] = "staff";
        options.Entries[Permission.ChatGuest] = "guest";

        options.CookieName = "acme_session";
        options.ClientId = "acme-hub";
        options.DeskPermission = Permission.DeskAgent;            // who may open the Desk
    })
    .AddErpDeskSweep("Support Team")
    .AddThreads();

app.UseRouting();
app.UseErpSignInOnApi(ErpAccessClaims.IsBanned);                  // a banned Person is shut out of the API
app.UseAuthorization();
app.MapHubCore();                                                 // maps GET /v1/me too
app.MapGet("/v1/reports", () => "...").RequirePermission(Permission.ChatAdmin);
```

- **Roles to Permissions.** `Roles` is the only place an ERP role is named. A role not listed means nothing to the Hub, and a
  role's name is case-sensitive. A turned-off or missing ERP user is banned and holds nothing.
- **Claims.** Hub Core reads the Person's ERP user once and puts the answer on the signed-in principal: one claim per
  Permission (its key: the `[JsonStringEnumMemberName]` name when the member has one, the member's name otherwise), or the
  banned claim. It trusts the answer for `CacheLifetime` (five minutes), so turning
  a user off locks them out within that time. To make a change show at once, remove `ErpAccessCache.KeyOf(personId)`
  (or everything by `ErpAccessCache.Tag`) from the `HybridCache`. Read the claims back with
  `ErpAccessClaims.PermissionsOf<Permission>(user)`.
- **Policies.** There is one authorization policy per Permission. `RequirePermission(permission)` and
  `RequireAnyPermission(...)` ask for them on a route; `ErpAccessClaims.PolicyOf(permission)` names the policy for
  `[Authorize]` (`permission:` and the Permission's key). `DeskPermission` registers the `hub:open:desk` policy that `GET /v1/hub/desk/open` asks for; leave it unset
  and any Person may open the Desk.
- **The entry Agent picker.** The Agent a Person chats with is the one their strongest Permission in `Entries` runs. The
  order of the enum is the order of strength, so declare the strongest first. A Person who holds none gets no Agent and the
  chat is refused. A company that wants its own rule registers `UseEntryAgentPicker<T>()`, before or after `AddErpAccess`,
  and it replaces this one. The host stops at startup when AgentCore's document declares no entry named in `Entries`.
- **`GET /v1/me`** (`HubRoutes.MePattern`) answers `{ id, name, email, banned, permissions, agent }`: the Person's ERP name
  and email, the Permissions they hold (their keys), and the key of the Permission that runs their Agent (`null` for none). It is
  the one `/v1` route a banned Person still reaches, and answers `banned: true` for a user the ERP no longer has, so the web
  page can tell them why instead of looping through the sign-in. The web package's `AuthGate` asks it.
- **The sign-in.** `AddErpAccess` adds the ERP sign-in and the cache itself, so `AddErpSignIn` is needed only to set the
  sign-in's own options, in either order. `ClientId` and `CookieName` go into the sign-in; `Auth:Erp:ClientId` in
  configuration overrides the client id. Where the ERP is on https, the cookie gets the `__Host-` prefix, so the browser
  refuses it from any other host or path, and is sent only over https. `/v1/me` is added to `BannedMayCall`.

## Linked apps

Hub Core knows one outside app by name, the Desk. Every other app a Person opens is a Linked app: an
`ILinkedApp` plug with an id (`App`), a one-time sign-in link, and a way to make (or adopt, by
email) and turn off the Person's user there. Hub Core ships no plug; the Implementation registers its own `ILinkedApp` in the services. When ERPNext is the front door
(ADR 0009), its Apps screen is the one window and the Hub draws no tiles.

- `LinkPerson.RunAsync(personId, app)` makes the Person's user and records the Linked user;
  `LinkPerson.UnlinkAsync(personId, app)` turns that user off and deletes the Linked user. A second
  unlink is not an error. An id with no plug is an `ArgumentOutOfRangeException`.
- Plugs whose users are one user in one outside app share a `UserGroup` (null, the default, means the
  plug's users are its own). Unlinking one of them only deletes that Linked user while the Person still
  has another app of the group; the user is turned off with the last one. Giving the Person a second app
  of the group adopts the same user. The host stops at startup when one group holds plugs of different
  kinds.
- The host stops at startup when two plugs share an id or one uses `desk`.

`GET /v1/hub/{app}/open` signs a Person in to an app from a plain browser visit, such as a frame's
source or an app's own login page that sends a signed-out visitor back (the Desk's `HUB_LOGIN_URL` is
`/v1/hub/desk/open`). It answers 401 to a Visitor or nobody, makes the Person's Linked user in that app
on the first visit, and redirects (302, `Cache-Control: no-store`) to the app's one-time sign-in link.
An unknown app, or a link that cannot be made, is 404. The Implementation may register an authorization
policy named `hub:open:{app}` to say who may open an app; a Person it refuses gets 403, and with no such
policy any Person may. A Person who opens the same app a fourth time inside a minute gets a plain 429
page ("Could not sign in ... Reload in a minute."), because Chatwoot allows only five one-time links per
user in five minutes and a failing link must not loop.

## The Desk image

Hub Core talks to the company's own Chatwoot. The company builds that image from stock Chatwoot and
copies the Hub files into it from `ghcr.io/lateef-khan/hub-desk:<version>`, a files-only image (no
Chatwoot inside) that each release pushes. The same `read:packages` token logs in to it. See
[desk-image/README.md](desk-image/README.md); the contact guard is required.

## The ERP app

The ERP's side of the ERP sign-in is a Frappe app, `hub_erp`: a UUID Person id for every ERP user, the
ERP as the OpenID Connect issuer with the Hub's OAuth Client, email-link sign-in at a short `/signin`
address, and the Hub's API user. It also sets up the rest of the site from code: the setup wizard, the
brand, Frappe's own links hidden, each user's modules by role, first-name usernames, the S3 bucket, the
app drawer and the external apps (Desk and the like, framed in ERPNext for their roles), then the company
app's own setup steps. It adds a Contact mark for who gets the PO email and a draft Purchase Order's "Send to
supplier" button, which mails the supplier an Excel with no prices. The company's own Frappe app sets the company values (the roles, the client id
and name, the email account name, the Company, the module map, its external apps, its setup steps) as
`hub_erp_*` keys in its `hooks.py`. The company's
ERPNext image copies the app from `ghcr.io/lateef-khan/hub-erp:<version>`, a files-only image that each
release pushes, with the same `read:packages` token. See
[erp-app/hub_erp/README.md](erp-app/hub_erp/README.md).

## The ops kit

The server tooling every company runs next to its Hub is a copier template in this repo (`copier.yml`,
`template/`, ADR 0012): the justfile recipes of each app, the compose files for PostgreSQL, Chatwoot,
ERPNext and the Cloudflare tunnel, the secrets scripts, the brand reader, Chatwoot's Desk setup and
branding, ERPNext's site setup, the ssh deploy to the company server, the ghcr.io login for the image
builds, and two CI checks. Postgres, Chatwoot and ERPNext stay stock images plus these files.

A company starts it once, from the root of its own repo, at a release tag:

```sh
pipx install copier
copier copy --vcs-ref v0.10.0 gh:lateef-khan/hub-core .
```

Copier asks for `stack_name` (the prefix of every Docker name: `<stack>-edge`, `<stack>-postgres`,
`<stack>-chatwoot-prod`), the Hub Core apps the stack runs, `stack_apps` (every app on the server in start
order, the company's own included), `server_host` and `server_dir` (the ssh alias and the folder there),
and `server_extra_paths`. The answers go in `.copier-answers.yml`. Copier reads this private repo, so it
needs a GitHub login or token with read access to its contents.

What it writes:

- **`hub/` is Hub Core's.** Copier rewrites it on every upgrade, and the company never edits it:
  `hub/ci/check-drift.sh` fails when a file there differs from the template at the pinned tag. It is
  committed, so the server deploy (`git archive`) ships it.
- **The starter files are the company's.** Copier writes each one only when it is missing, then never
  touches it again: the root `justfile`, `Directory.Build.props` (`HubCoreVersion`, the one pin),
  `.gitignore`, `brand/brand.env` and `brand/README.md`, `secrets/justfile` and `secrets/company.example.env`, each app's
  `justfile` and `compose.override.yaml`, `postgres/databases.tsv`, `chatwoot/Dockerfile` and
  `desk-teams.tsv`, `erpnext/apps.json`, `erpnext/image/Dockerfile` and `.dockerignore`, and `.github/workflows/deploy.yml`.

Each app's justfile imports Hub Core's recipes and can replace any of them; every app has the same
names (`up`, `down`, `logs` for local dev, `prod-up`, `prod-update`, `prod-down`, `prod-status`,
`prod-logs` for production). `hub/README.md` in the company repo says who owns which file and how to
extend each.

Upgrade with one recipe, which runs `copier update` to the new tag and writes the new
`HubCoreVersion`, so the packages, the image builds and the kit move together:

```sh
just hub-core-bump 0.11.0
```

The company's CI runs `hub/ci/check-version.sh` (every part takes the pinned version) and
`hub/ci/check-drift.sh` (`hub/` is the template at that version); `just hub-check` runs both.

Hub Core's CI tests the template with `tests/ops-kit/self-test.sh`: it makes a company repo from sample
answers, parses every justfile, checks every script and every compose file, and upgrades it to a newer
release to prove the company's files stay as they were.

## Retries

Hub Core retries safe calls (GET and the like, not POST) on the Desk client it registers, with the standard resilience handler from `Microsoft.Extensions.Http.Resilience`.
A POST that timed out may already have posted, so it is never retried. A timeout or an open circuit
surfaces as an `HttpRequestException` (the inner exception says which), like any other failed call.
The `HubCore.Chatwoot`, `HubCore.Frappe` and `HubCore.Twenty.SignIn` SDKs add no policy: a host that registers their clients itself adds its own
(`AddChatwootClient(...)` returns the `IHttpClientBuilder` for it).

## Configuration

Sections are bound from the `IConfiguration` given to `AddHubCore`. Environment variables use `__`
(`Chatwoot__Bot__ApiAccessToken`). Secrets stay out of the repo.

| Section | Keys | Used by |
|---|---|---|
| `Chatwoot` | `BaseUrl`, `AccountId` | Desk |
| `Chatwoot:Bot`, `:Service` | `ApiAccessToken` of that Desk identity | Desk |
| `Chatwoot:Admin` | `ApiAccessToken` of the admin Desk identity | Desk linking |
| `Chatwoot:Platform` | `PlatformToken` | Desk linking (creates Desk users) |
| `Desk` | `InboxIdentifier` (Desk, widget) and `InboxId` (Desk linking): the Chat inbox. `PhoneInboxId` (Phone, Desk linking): the Phone inbox | Desk, Desk linking, Phone |
| `Auth:Erp` | `Authority`, `ClientId`, `ClientSecret` (at least 32 characters), `ApiUrl`, `ApiKey`, `ApiSecret`, `SessionLifetime` (default 1 hour), `CookieName`, `SecurePolicy`, `DefaultReturnPath`, `SignOutReturnPath`, `ProtectedPathPrefixes`, `OpenPathPrefixes`, `BannedMayCall` | `AddErpSignIn` |
| `Desk:Sweep` | `Interval` (default 5 minutes) | `AddErpDeskSweep` |
| `Hub` | `DeskUrl` (the Desk's address; nothing in Hub Core reads it since 0.5.0) | Desk linking |
| `PublicChat` | `PublicPrefix`, `Pattern`, `Entry`, `VisitorHeader` (default `X-Hub-Visitor`), `Enabled`, rate limits | Public chat |
| `VisitorPhone` | `DefaultRegion` | Handoffs |
| `Callback` | `FallbackTeamId` | Handoffs |
| `PhoneTransfer` | `Departments`, `TestTarget`, `Via` (`Host`, the default, or `Refer`: the AI session sends a SIP REFER and Hub Core registers no transfer handler), `ReferDomain` (with `Refer`, targets become `sip:<digits>@<ReferDomain>` instead of `tel:<digits>`) | Phone |
| `Widget` | `AllowedOrigins`, `Path` | `UseWidgetFrameAncestors` |
| `ProxyHeaders` | `Enabled`, `ClientIpHeader` | `AddProxyHeaders` |
| `Cache` | `Redis` | `AddCache` |

A missing required key stops the app at startup and names the key.

## The web package

`@lateef-khan/hub-core-web` gives the Implementation its Vite app's parts; the Implementation keeps
the page shell, routing, and sign-in.

```tsx
import { HubAuthProvider, ChatApp, WidgetApp } from "@lateef-khan/hub-core-web";
import "@lateef-khan/hub-core-web/style.css";
```

- `HubAuthProvider` wraps the signed-in parts and takes the Implementation's `getToken`, `caller`,
  `signOut`, and `loginUrl`. Leave `getToken` out when the host signs Callers in with its own session
  cookie: requests then go out as they are, and the browser attaches the cookie.
- `AuthGate` (`title`, `loginUrl`): the sign-in gate for a host that uses `AddErpAccess`. It asks `GET /v1/me`, sends a
  signed-out page through the ERP's sign-in (`loginUrl`, default `/signin`) and back, tells a Person the ERP turned off that
  `<title>` is closed to them, and draws its children with the session already handed to every Hub part, so the Hub parts go
  straight inside it: `<AuthGate title="Acme"><ChatApp assistantName="Acme" /></AuthGate>`.
- `embed.js`: the one script another site adds to put the widget on its page. It is plain JavaScript, shipped as
  `@lateef-khan/hub-core-web/embed.js` (`dist/embed.js`); the Implementation serves it from the folder that holds its
  `widget.html`. See [web/README.md](web/README.md#the-embed-script).
- `ChatApp`: the staff chat and thread list (`assistantName`, `endpoint` — the AG-UI route, default the page's `data-agentcore-endpoint`, then `/v1/chat/agui`).
- `WidgetApp`: the Visitor's chat; no provider needed (`welcome`, and `visitorKey` / `visitorHeader`
  if they differ from `hub.visitor` / `X-Hub-Visitor`).

Peer dependencies, styles, and the generated API client are in [web/README.md](web/README.md).

## Upgrading to 0.5.0

0.5.0 removes the Launcher shell. ERPNext is the front door, so the Hub no longer draws tiles or a
page of its own.

- `AddLauncher()` is now `AddDeskLinking()`. It keeps `LinkPerson`, the Desk users and alerts, the Desk sign-in
  and `GET /v1/hub/{app}/open`. `AddErpDeskSweep` calls it for you.
- Gone from the .NET packages: `GET /v1/hub/apps`, `POST /v1/hub/{app}/sign-in` (and `HubAppList`, `HubSignIn`,
  `HubTile`), `ILauncherTiles` and `UseLauncherTiles`, `UseHubHost` and `MapHubPage`, `AddTwentyApp`, `AddFrappeApp`,
  and the `Hub` keys `Host`, `ChatPath`, `ChatTitle`, `HubPagePath` and `HubOnlyPages`. Take `app.UseHubHost()` and
  `app.MapHubPage()` out of the pipeline.
- `AddDeskLinking()` no longer needs an `IEntryAgentPicker`; only Threads does.
- Gone from `ILinkedApp`: `Name` and `TileUrl`. Drop them from your plugs.
- Gone from `HubCore.Frappe` and `HubCore.Twenty.SignIn`: `HubNote`, `SignInClient` (the `SignIn` property of the
  client), the clients' `TimeProvider` argument, `PublicUrl`, and for Frappe `HubSecret`. `HubCore` no longer depends
  on either package.
- Gone from `@lateef-khan/hub-core-web`: `LauncherApp`, `isHubAppId` and `HubAppId`.
- Gone from the repository: `erp-app/` (the `hub_sign_in` Frappe app). Remove it from the Frappe image.
