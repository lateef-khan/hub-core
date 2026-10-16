# Hub Core

Hub Core is the part of the Hub that is the same for every company: the Launcher, the public chat,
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
| `HubCore.Frappe` | Client SDK for a Frappe site, such as ERPNext or Frappe CRM (the Frappe Linked apps) |
| `HubCore.Twenty.SignIn` | Client SDK for the CRM sign-in add-on (the Twenty Linked app) |
| `@lateef-khan/hub-core-web` | The Hub web components (npm) |

The five NuGet packages and the npm package share one version, taken from the release tag
(`v0.1.0` gives `0.1.0`). Pushing a tag runs `.github/workflows/release.yml`.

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

The web package is in `web/` (see [web/README.md](web/README.md)).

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
  <PackageReference Include="HubCore" Version="0.4.0" />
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
//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}
legacy-peer-deps=true
```

`legacy-peer-deps` is needed because of a zustand peer range, explained in the
[web README](web/README.md#install).

### Wire it up

Hub Core sits on AgentCore: register AgentCore's services as the AgentCore README describes, but
let Hub Core map the chat. A host with the Launcher, the staff chat, and the public widget:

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
    .AddLauncher()
    .AddTwentyApp()     // a Linked app; leave out the ones you do not use
    .AddThreads()       // the staff chat and its thread list
    .AddPublicChat();   // adds the Desk too: the widget's turns go through it

// ... your sign-in

var app = builder.Build();

app.UseRateLimiter();
// ... your token check (UseAuthentication, UseAuthorization)
app.UseHubHost();          // after the token check, before the static files
app.UseStaticFiles();
app.MapHubCore();          // every feature's routes, the staff chat included
app.MapGet("/health", () => "ok");
app.MapHubPage();          // last: it is a fallback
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
| `AddLauncher()` | `GET /v1/hub/apps`, `POST /v1/hub/{app}/sign-in`, `GET /v1/hub/{app}/open` (see Linked apps below), Desk linking, and `LinkPerson` for the Desk and the Linked apps |
| `AddTwentyApp()` | The CRM as a Linked app (see Linked apps below) |
| `AddFrappeApp(id, name, path)` | One app on a Frappe site, such as the ERP or the CRM, as a Linked app (see Linked apps below) |
| `AddErpSignIn()` | Signs Persons in through an ERP on Frappe, and reads the ERP's users (see ERP sign-in below): `/signin`, `/signout`, `ErpUsers`, `ErpAccessReader`, `ErpPersonDirectory`; the host adds `app.UseErpSignInOnApi()` |
| `AddErpDeskSweep(role)` | Every five minutes, takes the Desk user of a Person whose ERP user is off, missing, or without the role out of the Chatwoot account (see ERP sign-in below) |
| `AddThreads()` | The staff chat (`/v1/chat/agui`, `/v1/chat/responses`), the thread list (`/v1/threads`), and the owner checks on them |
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
the Phone System's call data (`Desk:PhoneInboxId` is its number). A Desk user the Launcher makes joins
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
| `ICallerReader` | Who is the Caller (`Person` or `Visitor`)? Default `ClaimsCallerReader` reads the `NameIdentifier`, `Email`, and `Name` claims and the Visitor principal | Launcher, Threads |
| `IPersonDirectory` | The Person's name and email by id or email | Launcher; Handoffs with Phone |
| `IEntryAgentPicker` | Which AgentCore entry the Caller chats with, or none (the chat tile is then hidden, and the chat refused) | Launcher, Threads |
| `ILinkedUserStore` | Reads and writes the Desk and Linked app users linked to a Person | Launcher; Handoffs with Phone |
| `IPhoneSystem` | Transfer a call, list extensions, find the email of a line's owner | Phone |
| `IPhoneCallHandler` | Not registered by you: your Phone System client calls every registered handler, from a scope per call event | Handoffs with Phone |
| `ILauncherTiles` | Optional extra Launcher tiles (`UseLauncherTiles<T>()`), such as a settings tile | none |
| `ILinkedApp` | Optional: one outside app a Person signs in to from the Launcher (see Linked apps below) | none |

`HubCore.TestKit` in `tests/` has fakes of each port. It is not packed, so an Implementation cannot
reference it; copy a fake if you need one.

## ERP sign-in

An Implementation whose ERP runs on Frappe can make the ERP its front door (ADR 0009): staff sign in to
the ERP, and the Hub takes the ERP's word for who they are. Hub Core never knows how roles map to rights (ADR 0002);
the host does.

```csharp
builder.Services.AddHubCore(builder.Configuration)
    .UsePersonDirectory<ErpPersonDirectory>()
    .AddErpSignIn(options => options.ProtectedPathPrefixes = ["/v1", "/agui"])
    .AddErpDeskSweep("Support Team");

app.UseRouting();
app.UseErpSignInOnApi(user => user.HasClaim("banned", "true"));   // after UseRouting, before UseAuthorization
app.UseAuthorization();
app.MapHubCore();                                                  // maps /signin and /signout too
```

- **Sign-in.** `GET /signin?returnUrl=/path` sends the browser to the ERP's OAuth server (OpenID Connect, code flow,
  always with PKCE, because Frappe does not check the client secret when it trades a code). The ERP sends it back to
  `/signin-erp`, which you register on the ERP's OAuth Client. Frappe signs the ID token HS256 with the client secret
  and publishes no key set, so the secret must be at least 32 characters. The ID token's `sub` is the Person id and
  must be a UUID (the ERP user's `frappe` Social Logins row): a token without one fails the sign-in. The session is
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
  roles. `ErpAccessReader.ReadAsync(personId)` answers `ErpAccess(Banned, Roles)`: banned when the ERP user is off or
  missing. The host maps the roles onto its own permissions, and caches the answer for as long as it can be behind the
  ERP (Spirit AI: five minutes). `ErpPersonDirectory` is the `IPersonDirectory` of the ERP's users.
- **Sign-out.** `GET /signout` ends the Hub's session and goes to the ERP; with `?frame=1` it answers 204, for the ERP's
  own sign-out to load in a hidden frame.
- **The Desk sweep.** Turning an ERP user off locks them out of the Hub and of new Desk sign-ins at once, but their Chatwoot user
  stays in the account. `AddErpDeskSweep(role)` runs at start and every `Desk:Sweep:Interval`. For each member of the
  account that a Person holds through a Desk Linked user, it reads their ERP user. When it is off, missing, or no longer
  holds `role`, the Desk user leaves the account (Chatwoot drops their inbox memberships) and the Linked user is not
  ready. Their next Desk open, if the host's `hub:open:desk` policy lets them, puts them back (`LinkPerson`). When the
  ERP or Chatwoot cannot answer, nobody is taken out. Administrators and staff no Person holds are left alone.

## Linked apps

Hub Core knows one outside app by name, the Desk. Every other app a Person opens from the Launcher
is a Linked app: an `ILinkedApp` plug with an id (`App`), a tile label (`Name`), the address its
tile opens in the Launcher's frame (`TileUrl`, empty for no tile), a one-time sign-in link, and a
way to make (or adopt, by email) and turn off the Person's user there.

- A tile shows only for a Person with a ready Linked user in that app; without one, its sign-in
  answers 404. Tiles come after the Desk, in the order the plugs were added, then the
  Implementation's own tiles.
- `LinkPerson.RunAsync(personId, app)` makes the Person's user and records the Linked user;
  `LinkPerson.UnlinkAsync(personId, app)` turns that user off and deletes the Linked user. A second
  unlink is not an error. An id with no plug is an `ArgumentOutOfRangeException`.
- Plugs whose users are one user in one outside app, such as two apps on one Frappe site, share a
  `UserGroup` (null, the default, means the plug's users are its own). Unlinking one of them only
  deletes that Linked user while the Person still has another app of the group; the user is turned
  off with the last one. Giving the Person a second app of the group adopts the same user. The host
  stops at startup when one group holds plugs of different kinds.

Plugs Hub Core ships:

| Call | App | Needs |
|---|---|---|
| `AddTwentyApp()` | `crm`, named CRM | The CRM sign-in add-on of the Twenty fork; section `Twenty` |
| `AddFrappeApp(id, name, path)` | `id`, named `name`; the tile opens `path` on the site | A Frappe site (ERPNext, Frappe CRM) with the `hub_sign_in` Frappe app and an API key; section `Frappe`, one per site |

Add `AddFrappeApp` once per app on the site, such as
`.AddFrappeApp("erp", "ERP", "/desk").AddFrappeApp("crm", "CRM", "/crm")`. Every Frappe plug shares
the one `Frappe` section, one API client and one Frappe user per Person. The sign-in note carries the
plug's id as `aud`, and the site's `hub_apps` config maps that id to the page it lands on.

Every Frappe user the Hub makes or adopts gets a `hub` row in its Social Logins table (user id = the
Frappe user name), which marks it as a user who signs in through single sign-on: Frappe CRM then
does not send a user with no password to `/update-password`. A made user gets the row in the create
call. An adopted user without one gets it appended through `frappe.client.insert`, which keeps its
other rows, roles and password (a `PUT` of `social_logins` would replace the whole table); a turned-off
one is turned on first by its own `PUT`. The provider name needs no Social Login Key on the site.

An Implementation adds its own plug by registering an `ILinkedApp` in the services. The host stops
at startup when two plugs share an id or one uses `desk`. It does not check a plug's id against
`chat` or the ids of the Implementation's own tiles; tiles and frames are keyed by id, so keep them
apart.

The Hub signs a Person in to a Linked app only when that app's frame asks. So a framed visit to a
Linked app by someone signed out there must land on the Implementation's sign-in page with
`?app=<id>` (the Desk's `HUB_LOGIN_URL` and the ERP's `hub_login_url` do this). Framed, with the
Person signed in to the Hub, that page posts `{ type: "hub:needs-sign-in", app: "<id>" }` to the
Hub page, and the Launcher loads a one-time link from `POST /v1/hub/{app}/sign-in` in the frame. A
link the app refuses should land on the same page: a second ask within 10 s shows the Launcher's
"could not sign in" view instead of looping. An app the Hub cannot sign in to, such as
a plain Twenty, is not a Linked app: give it a new-tab tile through `ILauncherTiles` (`HubTile`
with `OpensInNewTab`).

`GET /v1/hub/{app}/open` signs a Person in to an app from a plain browser visit, such as a frame's
source or an app's own login page that sends a signed-out visitor back. It answers 401 to a Visitor
or nobody, makes the Person's Linked user in that app on the first visit, and redirects (302,
`Cache-Control: no-store`) to the app's one-time sign-in link. An unknown app, or a link that cannot
be made, is 404. The Implementation may register an authorization policy named `hub:open:{app}` to
say who may open an app; a Person it refuses gets 403, and with no such policy any Person may. A
Person who opens the same app a fourth time inside a minute gets a plain 429 page ("Could not sign
in ... Reload in a minute."), because Chatwoot allows only five one-time links per user in five
minutes and a failing link must not loop.

On sign-out the Launcher sends every open frame served from another origin to that origin's
sign-out page (`signOutPath`, default `/hub/sign-out`) and waits up to 3 s for its
`hub:signed-out`. An Implementation's own tile framed from another origin needs that page too, or
sign-out waits the full 3 s.

## The Desk image

Hub Core talks to the company's own Chatwoot. The company builds that image and copies the Hub
files into it. See [desk-image/README.md](desk-image/README.md); the contact guard is required.

## The ERP app

`AddFrappeApp` needs the `hub_sign_in` Frappe app in the company's Frappe image: the one-click
sign-in, the sign-out page and the signed-out redirect to the Hub. See
[erp-app/README.md](erp-app/README.md).

## Retries

Hub Core retries safe calls (GET and the like, not POST) on the clients it registers, the Desk's and
the Linked apps', with the standard resilience handler from `Microsoft.Extensions.Http.Resilience`.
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
| `Chatwoot:Admin` | `ApiAccessToken` of the admin Desk identity | Launcher |
| `Chatwoot:Platform` | `PlatformToken` | Launcher (creates Desk users) |
| `Desk` | `InboxIdentifier` (Desk, widget) and `InboxId` (Launcher): the Chat inbox. `PhoneInboxId` (Phone, Launcher): the Phone inbox | Desk, Launcher, Phone |
| `Twenty` | `BaseUrl`, `PublicUrl`, `HubSecret` | `AddTwentyApp` |
| `Frappe` | `BaseUrl`, `PublicUrl`, `ApiKey`, `ApiSecret`, `HubSecret` (at least 32 bytes), `NewUserRoles` (list; roles for users the Hub makes) | `AddFrappeApp` |
| `Auth:Erp` | `Authority`, `ClientId`, `ClientSecret` (at least 32 characters), `ApiUrl`, `ApiKey`, `ApiSecret`, `SessionLifetime` (default 1 hour), `CookieName`, `SecurePolicy`, `DefaultReturnPath`, `SignOutReturnPath`, `ProtectedPathPrefixes`, `OpenPathPrefixes`, `BannedMayCall` | `AddErpSignIn` |
| `Desk:Sweep` | `Interval` (default 5 minutes) | `AddErpDeskSweep` |
| `Hub` | `Host`, `DeskUrl`, `ChatPath`, `ChatTitle`, `HubPagePath`, `HubOnlyPages` | Launcher |
| `PublicChat` | `PublicPrefix`, `Pattern`, `Entry`, `VisitorHeader` (default `X-Hub-Visitor`), `Enabled`, rate limits | Public chat |
| `VisitorPhone` | `DefaultRegion` | Handoffs |
| `Callback` | `FallbackTeamId` | Handoffs |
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
  `signOut`, and `loginUrl`. Leave `getToken` out when the host signs Callers in with its own session
  cookie: requests then go out as they are, and the browser attaches the cookie.
- `ChatApp`: the staff chat and thread list (`assistantName`, `endpoint` — the AG-UI route, default the page's `data-agentcore-endpoint`, then `/v1/chat/agui`). `LauncherApp`: the Launcher (`title`, `adminHint`).
- `WidgetApp`: the Visitor's chat; no provider needed (`welcome`, and `visitorKey` / `visitorHeader`
  if they differ from `hub.visitor` / `X-Hub-Visitor`).

Peer dependencies, styles, and the generated API client are in [web/README.md](web/README.md).
