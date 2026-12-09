# Hub Core

Hub Core is the part of the Hub that is the same for every company: the files a company's Desk and ERP
images copy in, the `hub-agents` program (the chats, phone, knowledge search, the call log and staff
sign-in), and the server tooling. It is a set of private packages and images, not an app. The
Implementation signs its Persons in, decides their access and keeps its own data. Hub Core owns no
database.

Terms are in [GLOSSARY.md](GLOSSARY.md). The developer docs start at [docs/index.md](docs/index.md).

## Packages

| Package | What it holds |
|---|---|
| `hub-agents` (image) | One image on GHCR with the one Rust program, `hub-agents` (commands `serve`, `setup`, `health`): the chats, phone, knowledge search, the call log and staff sign-in side by side; built from [rust/](rust/README.md) |
| `hub-postgres` (image) | The Hub's PostgreSQL on GHCR: stock pgvector plus pgBackRest for the S3 backups; built from [postgres-image/](postgres-image/README.md) |
| `hub-open-webui` (image) | The Hub's Open WebUI on GHCR: the stock Open WebUI image plus LiteLLM for the doc router, so a new container downloads nothing; built from [open-webui-image/](open-webui-image/README.md) |
| `hub-agno` (image) | The Hub's AgentOS on GHCR: Agno's server with no agent, telemetry off and a required key; each company's ERP build makes its own image on it, with its agents, and runs it as a service of the ERP app; built from [agno-image/](agno-image/README.md) |
| `rust/crates/*` | The Rust workspace: the `hub-settings` helper, the Chatwoot, Open WebUI and GoTo SDK crates, and the programs (not published; see [rust/README.md](rust/README.md)) |

Every image shares one version, taken from the release tag (`v0.1.0` gives `0.1.0`): `hub-agents`, the
files-only images `hub-chatwoot` (the Hub files for the company's Chatwoot image) and `hub-erp` (the
`hub_erp` framework app for its ERP image), `hub-terminal`, `hub-ms365-mail`, `hub-postgres`, `hub-open-webui` and `hub-agno`. So does the ops kit, the server tooling
a company copies from `template/` with copier (see [The ops kit](#the-ops-kit)).
Pushing a tag runs `.github/workflows/release.yml`. It builds each image, runs that image's checks, and
pushes it only when they pass; it also keeps only the last 10 versions of each `hub-*` image on GHCR.
CI on a pull request (`.github/workflows/ci.yml`) runs the fast checks and builds no image (see [docs/ci/index.md](docs/ci/index.md)).

## Develop Hub Core

To check an ERP change in a live site of your own, see [erp-app/test-site](erp-app/test-site/README.md): one ready-made starter snapshot, copied into a separate site per branch in a few minutes.

The Rust workspace is in `rust/` (see [rust/README.md](rust/README.md)). The ops kit's test is
`tests/ops-kit/self-test.sh`; it needs copier, just, docker, shellcheck and jq.

## Use Hub Core in an Implementation

### Locally, next to the Implementation

Check this repo out beside the Implementation (`../hub-core`) and set `HUB_CORE_LOCAL=1`: the Chatwoot
and the ERP image builds then copy the Hub files from the checkout, with no pack and no login.

### From the private feeds

The images live on GHCR under the `lateef-khan` account. Reading them needs a classic personal access
token with `read:packages`. One such token reads every Hub Core artifact: the `hub-chatwoot` and `hub-erp`
files images (see [The Chatwoot image](#the-chatwoot-image) and [The ERP app](#the-erp-app)).
A consuming repository can keep it as a secret, so nobody has to grant that repository access to each
package by hand. (A workflow's built-in `GITHUB_TOKEN` also works, but only after the owner gives the
repository access to each package.) Keep the token in an environment variable, never in the file.

## The Chatwoot image

Hub Core talks to the company's own Chatwoot. The company builds that image from stock Chatwoot and
copies the Hub files into it from `ghcr.io/lateef-khan/hub-chatwoot:<version>`, a files-only image (no
Chatwoot inside) that each release pushes. The same `read:packages` token logs in to it. See
[chatwoot-image/README.md](chatwoot-image/README.md); the contact guard is required.

## The ERP app

The ERP's side of staff sign-in is a framework app, `hub_erp`: a UUID Person id for every ERP user, the
ERP as the OpenID Connect issuer with the Hub's OAuth Client, email-link sign-in at a short `/signin`
address, and the Hub's API user. It also sets up the rest of the site from code: the setup wizard, the
brand, the framework's own links hidden, each user's modules by role, first-name usernames, the S3 bucket, the
app drawer and the external apps (Desk and the like, framed in the ERP for their roles), then the company
app's own setup steps. It adds a Contact mark for who gets the PO email and a draft Purchase Order's "Send to
supplier" button, which mails the supplier an Excel with no prices. The company's own framework app sets the company values (the roles, the client id
and name, the email account name, the Company, the module map, its external apps, its setup steps) as
`hub_erp_*` keys in its `hooks.py`. The company's
ERP image copies the app from `ghcr.io/lateef-khan/hub-erp:<version>`, a files-only image that each
release pushes, with the same `read:packages` token. See
[erp-app/hub_erp/README.md](erp-app/hub_erp/README.md).

## The ops kit

The server tooling every company runs next to its Hub is a copier template in this repo (`copier.yml`,
`template/`): the justfile recipes of each app, the compose files for PostgreSQL, Chatwoot,
the ERP, Open WebUI, Agno and the Cloudflare tunnel, the secrets scripts, the brand reader, Chatwoot's Desk setup and
branding, the ERP's site setup, the ssh deploy to the company server, the registry logins, the one
build script of each of the Chatwoot and the ERP images (`hub/<app>/build.sh`), the server
monitoring (`monitoring`, see `template/hub/README.md`), and two CI checks.
Chatwoot and the ERP stay stock images plus these files, built by the company's CI; Postgres and Open WebUI run
Hub Core's own `hub-postgres` image (`postgres-image/`) and `hub-open-webui` image (`open-webui-image/`), and Agno
runs `hub-agno` (`agno-image/`).

A company starts it once, from the root of its own repo, at a release tag:

```sh
pipx install copier
copier copy --vcs-ref v0.10.0 gh:lateef-khan/hub-core .
```

Copier asks for `stack_name` (the prefix of every Docker name: `<stack>-edge`, `<stack>-postgres`,
`<stack>-chatwoot-prod`), the Hub Core apps the stack runs, `stack_apps` (every app on the server in start
order, the company's own included), `image_registry` (where the company's images live, such as
`ghcr.io/<owner>`; no default), `image_keep` (how many releases of each image the server keeps),
`server_host` and `server_dir` (the ssh alias and the folder there), and `server_extra_paths`. The
answers go in `.copier-answers.yml`. Copier reads this private repo, so it needs a GitHub login or
token with read access to its contents.

What it writes:

- **`hub/` is Hub Core's.** Copier rewrites it on every upgrade, and the company never edits it:
  `hub/ci/check-drift.sh` fails when a file there differs from the template at the pinned tag. It is
  committed, so the server deploy (`git archive`) ships it.
- **The starter files are the company's.** Copier writes each one only when it is missing, then never
  touches it again: the root `justfile`, `.gitignore`, `brand/brand.env` and `brand/README.md`, `secrets/justfile` and `secrets/company.example.env`, each app's
  `justfile` and `compose.override.yaml`, `postgres/databases.tsv`, `chatwoot/Dockerfile`,
  `desk-teams.tsv` and `inboxes.tsv`, `open-webui/agents.yaml`, `open-webui/kb.yaml`, `open-webui/prompts/*`,
  `open-webui/skills/*` and `open-webui/voice/*`, `erpnext/apps.json`, `erpnext/image/Dockerfile` and `.dockerignore`, and `.github/workflows/deploy.yml`.

Each app's justfile imports Hub Core's recipes and can replace any of them; every app has the same
names (`up`, `down`, `logs` for local dev, `prod-up`, `prod-update`, `prod-down`, `prod-status`,
`prod-logs` for production). `hub/README.md` in the company repo says who owns which file and how to
extend each.

Upgrade with one recipe, which runs `copier update` to the new tag and writes the new
pin (`_commit` in `.copier-answers.yml`), so the image builds and the kit move together:

```sh
just hub-core-bump 0.11.0
```

The company's CI runs `hub/ci/check-version.sh` (every part takes the pinned version) and
`hub/ci/check-drift.sh` (`hub/` is the template at that version); `just hub-check` runs both. On a pull
request it also runs `hub/ci/check-names.py`, the check of the names rule in `hub/conventions/naming.md`.

Every image the server runs is built by CI. A company cuts a release tag such as `v2026.11.1`
(`vYYYY.MM.N`); its `deploy.yml` runs `just images-release`, which builds and pushes the Chatwoot and
the ERP images to `image_registry`, tagged with the release, and removes old versions. The server
never builds: `just server deploy <app> v2026.11.1` ships the code at the tag, and the app's
`prod-update` pulls that release's image (and, for the ERP, takes a backup before the migrate). The
laptop builds only for local dev. `hub/README.md` in the company repo has the whole flow.

Hub Core's CI tests the template with `tests/ops-kit/self-test.sh`: it makes a company repo from sample
answers, parses every justfile, checks every script and every compose file, runs the image release, the
server pull and the registry clean-up with a fake docker, and upgrades it to a newer
release to prove the company's files stay as they were.
