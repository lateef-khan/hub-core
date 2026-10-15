# Linked Apps and the ERP Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.
> This is a **short plan** (owner's choice): it names files, seams and tests per task. It has no code.

**Goal:** Hub Core stops naming the CRM: every outside app except the Desk is a Linked app plug. A new ERPNext plug gives one-click sign-in and ERP users. Spirit AI swaps Twenty for ERPNext and drops Twenty.

**Architecture:** One Hub Core port, `ILinkedApp`, replaces the hard-coded CRM (ADR 0008). Each plug is an SDK (ADR 0007) plus a small `Add<Vendor>App()` feature. The ERPNext side is a small Frappe app that Hub Core ships as source, as it ships `desk-image/` (ADR 0006).

**Spec:** `GLOSSARY.md` (Linked app, CRM, ERP), `docs/adr/0003`, `0006`, `0007`, `0008`.

**Repos:** hub-core `/mnt/HDD/Projects/hub-core` branch `feat/hub-core-build`; SpiritAI `/mnt/HDD/Projects/SpiritAI` branch `feat/hub-core`. The owner's uncommitted ERPNext work (`erpnext/`, 7 changed files) is on that SpiritAI branch: commit it first, as its own commit, before any task touches SpiritAI.

## Owner decisions (2026-10-14)

- Linked apps are generic plugs (A). The Twenty plug stays in Hub Core, unused by Spirit.
- No production Twenty data: Twenty is removed from Spirit, nothing is moved.
- MariaDB stays inside `erpnext/`. Backups stay the S3 app's daily backup; point-in-time restore may come later.
- Frappe apps:
  - `hub_sign_in` lives in hub-core (`erp-app/`): it must match the SDK's sign-in note, so they change together.
  - Reusable extensions live in their own public repo, `MatthewHsu1/erp-apps` (`/mnt/HDD/Projects/erp-apps`), one Frappe app per feature a company would install alone, no company names. Not created until the first extension is built; not part of this plan.
  - Company-only changes go in one company app, with a Frappe module per feature. It extends the generic apps (hooks, custom fields, `required_apps`), never copies them.

## Global Constraints

Everything in `docs/plan.md` Global Constraints and Production conventions still holds: no company names in hub-core code, `internal sealed` by default, PublicAPI files, XML docs, 0 warnings, tests only with an outside source of truth, no absence tests, no push, no AI attribution.

## Facts found (2026-10-14 probe of `spirit-erpnext:local`)

- nginx sends `X-Frame-Options: SAMEORIGIN` (`/etc/nginx/snippets/security_headers.conf`): the Launcher cannot frame ERPNext until the image changes it to `Content-Security-Policy: frame-ancestors 'self' <HUB_ORIGIN>`.
- Frappe has `LoginManager.login_as(user)` (`frappe/auth.py:356`): a whitelisted method can sign a user in.
- The session cookie is `SameSite=Lax`. Hub and ERP share a site (`*.spirit.localhost`, `*.<company domain>`), so it reaches a frame.

## Review Focus

1. A Linked app with no ready Linked user shows no tile, and its sign-in answers 404.
2. A note used twice, or older than its lifetime, does not sign anyone in.
3. Adopting an ERP user that already has the Person's email keeps its roles.
4. Turning a Person off in the ERP leaves their documents; a second turn-off is not an error.
5. A host with no Linked apps still starts and lists the chat, the Desk and its own tiles.

---

## Chunk 1 — Hub Core: Linked apps (Opus)

### Task 1: The `ILinkedApp` port

- Create `src/HubCore/Launcher/ILinkedApp.cs` (public): `string App`, `string Name`, `string TileUrl` (empty = no tile), `Task<Uri?> SignInUrlAsync(LinkedUser, ct)`, `Task<string> CreateUserAsync(string name, string email, ct)` (makes or adopts, returns the external id), `Task RemoveUserAsync(string externalId, ct)` (turn off; a second call is not an error). Fold `IHubAppSignIn` into it.
- `HubEndpoints.ListAsync`: chat, Desk, then each registered `ILinkedApp` in registration order (ready Linked user → framed tile; app without sign-in → new-tab tile), then `ILauncherTiles`.
- `LinkPerson.RunAsync`: Desk as today; any other app through its `ILinkedApp`; unknown app → `ArgumentOutOfRangeException`. Add `UnlinkAsync(personId, app)` that calls `RemoveUserAsync` and deletes the Linked user.
- `HubApps.Crm` and `HubOptions.CrmUrl` go. The Twenty plug becomes `AddTwentyApp()` (rename of `AddCrmSignIn`), app id `crm`, name `CRM`.
- Web: `HubAppId` becomes `string`; `hub-messages.util.ts` accepts any registered tile id; `hub-app-icon.tsx` gets a generic icon for unknown ids and an `erp` icon.
- Tests: move the CRM launcher/link tests onto a fake `ILinkedApp`; Review Focus 1 and 5; one Twenty plug test proves the rename.
- README: "Linked apps" section replaces the CRM add-on section.

## Chunk 2 — The ERPNext plug (Sonnet high)

### Task 2: `HubCore.ErpNext` SDK

- New packable project `src/HubCore.ErpNext` + `tests/HubCore.ErpNext.Tests`, same shape as `HubCore.Chatwoot`: `ErpNextClient` root; `Users` group on Frappe's REST API (`GET /api/resource/User?filters=[["email","=",…]]`, `POST /api/resource/User`, `PUT /api/resource/User/{name}` with `enabled: 0`), auth header `token <ApiKey>:<ApiSecret>`; `SignIn.CreateUrl(userName)` builds `<PublicUrl or BaseUrl>/api/method/hub_sign_in.sign_in?note=<HS256 JWT>` with `sub`, `aud = "erp"`, `exp` 60 s, `jti`. Options: `BaseUrl`, `PublicUrl`, `ApiKey`, `ApiSecret`, `HubSecret`, validated on start. `ErpNextApiException : HttpRequestException`. Models: `User`, `CreateUserRequest`. New users: `user_type = "System User"`, `send_welcome_email = 0`, no roles.
- Tests: recorded Frappe payloads (take real ones from the local ERPNext); a note decodes with the secret and carries the claims above.
- Release workflow: the package count check goes from 4 to 5.

### Task 3: `AddErpNextApp()`

- `src/HubCore/Launcher/ErpNextApp.cs` (`ILinkedApp`, app `erp`, name `ERP`, tile `/app`), `AddErpNextApp()` reading section `ErpNext`, with `AddSafeRetries()`.
- Tests: Review Focus 3 and 4 through `LinkPerson` with replayed payloads.

### Task 4: The `hub_sign_in` Frappe app

- Create `erp-app/hub_sign_in/` in hub-core (a standard Frappe app, MIT licence header like other Frappe apps) and `erp-app/README.md`:
  - `hub_sign_in.sign_in(note)` — `allow_guest`, GET: verify HS256 with site config `hub_secret`, `aud == "erp"`, `exp`; reject a used `jti` (store it in `frappe.cache` until `exp`); refuse a disabled user; `login_as(sub)`; redirect to `/app`.
  - `www/hub/sign-out` page: log out, then `postMessage({type: "hub:signed-out"}, HUB_ORIGIN)` the way `desk-image/` does.
  - README: how an Implementation installs it (`apps.json` or a copy in its image), the nginx `frame-ancestors` change, `bench --site <site> set-config hub_secret`.
- Tests: Frappe unit tests run in the dev bench (`erpnext/dev`): Review Focus 2; a good note signs in; a wrong `aud` is refused.

## Chunk 3 — Spirit switch to ERPNext (Sonnet high, review Opus)

### Task 5: Spirit's ERPNext image

- `erpnext/`: build `hub_sign_in` into the image (copy from hub-core like the Desk image does, or `apps.json` — choose what builds offline-safe); add it to `setup/site.sh` install list; set `hub_secret` from `ERPNEXT_HUB_SECRET`; make an API user for the Hub and print where its key goes; replace the nginx `X-Frame-Options` snippet with `frame-ancestors 'self' $HUB_ORIGIN`.
- Proof: `just erpnext up`, then curl the sign-in with a note made by the SDK test helper → 302 to `/app` with a `sid` cookie.

### Task 6: Spirit C# and web

- `Program.cs`: `.AddErpNextApp()` instead of the Twenty plug. Config `ErpNext__*`.
- Settings (`AppUsers.cs`, `PersonAdding.cs`, `PersonRemoval.cs`, `PeopleEndpoints.cs`, `People.cs`): CRM → the Linked app `erp`, through `LinkPerson` / `ILinkedApp` only (no SDK calls in Spirit). Drop the Twenty "last admin" mapping.
- Migration: `ck_linked_user_app` allows `('desk', 'erp')`; delete `crm` rows first.
- Web: Settings labels CRM → ERP.
- Tests: update Settings tests to ERP payloads.

### Task 7: Remove Twenty from Spirit

- Delete `twenty/`. Remove it from the root `justfile` `stack_apps`, `spirit-srv-030/justfile` (`paths`, app lists), `postgres/setup.sql` (database and user) and `postgres/README.md`, `cloudflared/README.md` (tunnel row `crm.` → `erp.`), `fly.toml`, CI.
- Secrets: drop every `TWENTY_*` / `Twenty__*` key from `example.env`, `dev.env`, `prod.env` (names only; never print values); add `ErpNext__BaseUrl`, `ErpNext__PublicUrl`, `ErpNext__ApiKey`, `ErpNext__ApiSecret`, `ErpNext__HubSecret` and `ERPNEXT_HUB_SECRET` (same value as `ErpNext__HubSecret`), `ERPNEXT_HUB_ORIGIN`.
- Docs: `CLAUDE.md`, `CONTEXT.md`, READMEs.

### Task 8: Owner live check

- `just erpnext up`, `just chatwoot up`, `just spirit run`; sign in; Settings → give yourself the ERP; Launcher shows the ERP tile and opens it in the frame signed in; sign out signs out of the ERP too.

## Later (not in this plan)

- Archive the Twenty fork, `platform-app`, and their images (owner).
- Fly secrets and the server env push at release (owner).
- MariaDB point-in-time restore, if a day of lost ERP work is too much.
