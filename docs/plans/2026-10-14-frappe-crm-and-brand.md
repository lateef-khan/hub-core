# Frappe CRM and One Brand Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.
> Short plan (owner's choice): files, seams and tests per task, no code.

**Goal:** Frappe CRM runs on the same Frappe site as ERPNext and gets its own Launcher tile (`crm`) next to the ERP (`erp`), both signed in by one Hub sign-in; and every company app takes its name and logo from one `brand/` folder.

**Builds on:** `docs/plans/2026-10-14-linked-apps-erp.md` (done). Same repos and branches: hub-core `feat/hub-core-build`, SpiritAI `feat/hub-core`. Ledger: `docs/superpowers/sdd/linked-apps-erp/progress.md` (append, new section).

## Owner decisions (2026-10-14)

- **Change (later 2026-10-14): the Hub shows only the ERP tile. Frappe CRM is installed on the ERPNext site and reached from inside ERPNext, not from a Hub tile.** Spirit adds one Frappe plug (`erp`, `/desk`); `hub_apps` = `{"erp": "/desk"}`; no `crm` Linked app, no Settings CRM row, the link check stays `('desk', 'erp')`. Hub Core keeps the per-app plug and shared-user groups (generic, already built). Q1 and Q3 no longer apply to Spirit.

- Q1 A: one Frappe user can stand behind several Linked apps on one site. Taking one app away only drops that link; the Frappe user is turned off only when the Person loses their last app on that site.
- Q2 A: the sign-in note names its app (`aud` = app id). `hub_sign_in` looks the landing page up in site config (`erp` → `/desk`, `crm` → `/crm`). Hub Core has one generic Frappe plug, added once per app with an id, a name and a path.
- Q3 B: the old Twenty `crm` links stay deleted; staff give CRM again in Settings.
- Q4: new users get no roles; Frappe CRM shows "not permitted" until an admin gives a sales role.
- Q5 A: one `brand/` folder at the SpiritAI root (logos + `brand.env`: name, short name, colours, links; settings, not secrets). Each app's setup reads it. `src/web/src/brand.css` stays hand-written with the same colours.

## Rulings (controller)

- R9: `HubCore.ErpNext` becomes `HubCore.Frappe` (`FrappeClient`, `FrappeOptions`, section `Frappe`, `FrappeApiException`): its API is Frappe's, not ERPNext's, and nothing is published yet. The plug is `AddFrappeApp(id, name, path)`; Spirit calls it twice. Cost if wrong: a rename back before the first release.
- R10: Linked apps that share one outside user say so with `ILinkedApp.UserGroup` (null = own user). `LinkPerson.UnlinkAsync` calls `RemoveUserAsync` only when no other Linked user of the Person in the same group remains. Cost if wrong: one interface member.

## Review Focus

1. A Person with ERP and CRM loses CRM: the Frappe user stays on and the ERP tile still signs in.
2. A Person loses their last Frappe app: the user is turned off.
3. A note for `crm` lands on `/crm`; a note for an app the site does not list is refused.
4. A Person who has the ERP is given the CRM: no second Frappe user; the same id is recorded.
5. The brand name and logo appear in Chatwoot, ERPNext and Frappe CRM after `setup` runs, and a re-run changes nothing.

---

## Chunk A — Hub Core (Opus)

### Task 1: Frappe plug, per app
- Rename per R9 (projects, namespaces, tests, PublicAPI files, release package names, README, ADR 0008 wording if needed, GLOSSARY: CRM "such as Frappe CRM or Twenty", ERP "such as ERPNext").
- The plug takes `id`, `name`, `path` as arguments; the site settings (BaseUrl, PublicUrl, ApiKey, ApiSecret, HubSecret, NewUserRoles) stay one section.
- Note: `aud` = the plug's app id (was the fixed `erp`).
- R10: `ILinkedApp.UserGroup`; Frappe plugs use one group per site (e.g. `frappe:<BaseUrl>`); Twenty null. Startup check: two plugs in one group must agree on how users are made (same client) — keep it simple: same group → same `FrappeClient`.
- Tests: Review Focus 1, 2, 4 through `LinkPerson`; two Frappe plugs list two tiles in order; note `aud` per app.

### Task 2: `hub_sign_in` lands per app
- Site config `hub_apps` (JSON map app id → path, e.g. `{"erp": "/desk", "crm": "/crm"}`). The note's `aud` must be a key; redirect to its path. A refused note and a guest `/login` keep going to `hub_login_url` with `app=<id>` — for a guest `/login` with no app known, keep today's behaviour (`hub_login_url` default app from site config `hub_default_app`, or `erp` if unset — choose and document).
- `/crm` guest visits: Frappe CRM's own login redirect must also reach `hub_login_url?app=crm` (check how `/crm` sends a guest to login in v1.87.0 and hook it the same way).
- Sign-out page posts `app` of the frame that loaded it (or both — check what the Launcher expects).
- Tests (pytest): Review Focus 3; per-app redirect; unknown app refused; `/crm` guest path.
- README: `hub_apps`, `hub_default_app`.

## Chunk B — Spirit (Sonnet high, review Opus)

### Task 3: Frappe CRM on the ERPNext site
- `erpnext/apps.json`: add `https://github.com/frappe/crm` at tag `v1.87.0`; `setup/site.sh`: `install-app crm`, set `hub_apps` (`{"erp":"/desk","crm":"/crm"}`); README (apps, update steps).
- Rebuild (`just erpnext up`, db stays). Prove: `/crm` loads; a `crm` note lands on `/crm`; a guest `/crm` goes to the Hub with `app=crm`.

### Task 4: Spirit switches to two Frappe plugs
- `Program.cs`: `.AddFrappeApp("erp", "ERP", "/desk").AddFrappeApp("crm", "CRM", "/crm")`; config section `ErpNext__*` → `Frappe__*` (secrets names: example.env, dev.env, prod.env, push mapping, Fly workflow; names only, never print values).
- Migration: `ck_linked_user_app` allows `('desk', 'erp', 'crm')` (old Twenty `crm` rows were already deleted).
- Settings and web: a CRM row/toggle next to ERP; labels.
- Tests: Settings with both apps; Review Focus 1–2 at Spirit's level where its code decides anything.

### Task 5: One brand folder
- `brand/` at the SpiritAI root: `brand.env` (`BRAND_NAME`, `BRAND_SHORT_NAME`, `BRAND_PRIMARY_COLOR`, `BRAND_PRIMARY_COLOR_DARK`, `BRAND_WEBSITE_URL`, …) and logo files (move `chatwoot/brand/spirit-logo.png` here; add favicon/dark variants only if the apps take them). `brand/README.md`: which app reads which value, and that `src/web/src/brand.css` must use the same colours.
- Chatwoot: `setup/branding.sh` and the Dockerfile read `brand/`.
- ERPNext + Frappe CRM: `setup/site.sh` sets the app name, logo and favicon (Website Settings / Navbar Settings / System Settings as v16 names them) and Frappe CRM's brand settings (check v1.87.0's settings doctype); logos into the image or the site's public files.
- Hub: `Hub:ChatTitle` from `BRAND_NAME` where Spirit's run recipes already pass settings; otherwise document it.
- Prove Review Focus 5 live.

### Task 6: Owner live check
- `just erpnext up`, `just chatwoot up`, `just spirit run`; give yourself ERP and CRM; both tiles open signed in; take CRM away → ERP still works; brand name/logo in Desk, ERP, CRM.
