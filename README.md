# Hub Core

Hub Core is the part of the Hub that is the same for every company: the chat web components, the
files a company's Desk and ERP images copy in, the `hub-agents` program (web chat, phone, knowledge
search, the call log and staff sign-in), and the server tooling. It is a set of private packages and
images, not an app. The Implementation owns its web app, signs its Persons in, decides their access and
keeps its own data. Hub Core owns no database.

Terms are in [GLOSSARY.md](GLOSSARY.md); the decisions behind them are in [docs/adr](docs/adr).

## Packages

| Package | What it holds |
|---|---|
| `@lateef-khan/hub-core-web` | The Hub web components (npm) |
| `hub-agents` (image) | One image on GHCR with the one Rust program, `hub-agents` (commands `serve`, `setup`, `health`): web chat, phone, knowledge search, the call log and staff sign-in side by side; built from [rust/](rust/README.md) |
| `rust/crates/*` | The Rust workspace: the `hub-settings` helper, the Chatwoot, Open WebUI and GoTo SDK crates, and the programs (not published; see [rust/README.md](rust/README.md)) |

The npm package shares one version, taken from the release tag
(`v0.1.0` gives `0.1.0`). So do two files-only images on GHCR: `hub-desk`, the Hub files for the
company's Chatwoot image, and `hub-erp`, the `hub_erp` Frappe app for its ERPNext image. So does the
ops kit, the server tooling a company copies from `template/` with copier (see [The ops kit](#the-ops-kit)).
Pushing a tag runs `.github/workflows/release.yml`.

## Develop Hub Core

To check an ERPNext change in a live site of your own, see [erp-app/test-site](erp-app/test-site/README.md): one ready-made starter snapshot, copied into a separate site per branch in a few minutes.

The web package is in `web/` (see [web/README.md](web/README.md)). The Rust workspace is in `rust/`
(see [rust/README.md](rust/README.md)). The ops kit's test is
`tests/ops-kit/self-test.sh`; it needs copier, just, docker, shellcheck and jq.

## Use Hub Core in an Implementation

### Locally, next to the Implementation

Check this repo out beside the Implementation (`../hub-core`) so an edit here shows up there with
no pack. For the web package, point at the checkout: `"@lateef-khan/hub-core-web": "file:../../../hub-core/web"`.
A `file:` link resolves the package's peers from `hub-core/web/node_modules`, which gives the page two
copies of React and of the contexts. Set `resolve.dedupe` in the web app's Vite config to `react`,
`react-dom`, `@tanstack/react-query`, and the `@assistant-ui/*` packages.

### From the private feeds

The packages live on GitHub Packages under the `lateef-khan` account. Reading them needs a classic
personal access token with `read:packages`. One such token reads every Hub Core artifact: the npm
package, and the `hub-desk` and `hub-erp` files images on GHCR (see
[The Desk image](#the-desk-image) and [The ERP app](#the-erp-app)).
A consuming repository can keep it as a secret, so nobody has to grant that repository access to each
package by hand. (A workflow's built-in `GITHUB_TOKEN` also works, but only after the owner gives the
repository access to each package.) Keep the token in an environment variable, never in the file.

`.npmrc` in the web app:

```ini
@lateef-khan:registry=https://npm.pkg.github.com
//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}
legacy-peer-deps=true
```

`legacy-peer-deps` is needed because of a zustand peer range, explained in the
[web README](web/README.md#install).

## The Desk image

Hub Core talks to the company's own Chatwoot. The company builds that image from stock Chatwoot and
copies the Hub files into it from `ghcr.io/lateef-khan/hub-desk:<version>`, a files-only image (no
Chatwoot inside) that each release pushes. The same `read:packages` token logs in to it. See
[desk-image/README.md](desk-image/README.md); the contact guard is required.

## The ERP app

The ERP's side of staff sign-in is a Frappe app, `hub_erp`: a UUID Person id for every ERP user, the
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
`HubCoreVersion`, so the npm package, the image builds and the kit move together:

```sh
just hub-core-bump 0.11.0
```

The company's CI runs `hub/ci/check-version.sh` (every part takes the pinned version) and
`hub/ci/check-drift.sh` (`hub/` is the template at that version); `just hub-check` runs both.

Hub Core's CI tests the template with `tests/ops-kit/self-test.sh`: it makes a company repo from sample
answers, parses every justfile, checks every script and every compose file, and upgrades it to a newer
release to prove the company's files stay as they were.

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
- `AuthGate` (`title`, `loginUrl`): the sign-in gate for a host that answers `GET /v1/me`. It asks that route, sends a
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
