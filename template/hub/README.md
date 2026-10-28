# hub/: Hub Core's ops kit

Everything in this folder is Hub Core's. Copier wrote it from Hub Core's template at the release in
`.copier-answers.yml` (`_commit`), and rewrites it on every upgrade. Never edit a file here:
`hub/ci/check-drift.sh` fails the build when one differs from the template. To change one, change it
in Hub Core and take the release that has it.

The company's own files sit next to this folder. Copier wrote them once, as a start, and never
touches them again.

## Who owns what

| Hub Core (`hub/`, rewritten on upgrade) | The company (written once, then edited freely) |
| --- | --- |
| `just/app.just`, `just/service.just`: the shared recipes of every app | `<app>/justfile`: imports Hub Core's recipes, adds its own, overrides any |
| `<app>/<app>.just`, `<app>/compose*.yaml`: Postgres, Chatwoot, ERPNext, Open WebUI, the tunnel | `<app>/compose.override.yaml`: any compose change, merged last |
| `just/stack.just`: `stack-up`, `stack-down`, `stack-status`, `hub-core-bump`, `hub-check` | `justfile`: the root, with a `mod` per app |
| `server/server.just`: ship the code over ssh and run recipes on the server | `Directory.Build.props`: `HubCoreVersion`, the one Hub Core pin |
| `secrets/*.sh`, `secrets/secrets.just`, `secrets/hub.example.env` | `secrets/justfile`, `secrets/company.example.env`: the company's keys |
| `brand/value.sh`: reads one brand key | `brand/brand.env`, `brand/logos/`: the name, logo and links |
| `chatwoot/desk-setup.sh`, `branding.sh`, `check-hub.sh`, `oklch-hex.sh`, `widget-snippet.sh` | `chatwoot/Dockerfile`, `chatwoot/desk-teams.tsv` |
| `erpnext/site.sh`, `build.sh`, `nginx/`, `dev/` | `erpnext/apps.json`, `erpnext/image/Dockerfile` and the company's Frappe app |
| `postgres/Dockerfile`, `schedule.sh`, `setup.sql` | `postgres/databases.tsv`: one row per app's database |
| `open-webui/open-webui.just`, `compose*.yaml`, `env.sh`, `check.sh`, `terminal-profile.sh`, `tools/`, `filters/`, `skills/` | `open-webui/agents.yaml`, `kb.yaml`, `prompts/`, `voice/`, `tools/`, `skills/`: the agents, the knowledge search, the phone voice, the company's own Open WebUI tools and its skills |
| `registry/with-registry.sh`: the ghcr.io login for the image builds and the Open WebUI prod pulls | `.github/workflows/deploy.yml` |
| `ci/check-drift.sh`, `ci/check-version.sh` | |
| `settings.just`: the copier answers (`STACK_NAME`, the server, the apps) | `.copier-answers.yml` is copier's: change an answer with copier |

## The settings

`settings.just` holds copier's answers. Change one with
`copier update --defaults --vcs-ref=:current: --data <question>=<value>`, then commit. The
`--vcs-ref=:current:` keeps `hub/` at the pin; without it copier moves to the newest tag:

- `stack_name` (`STACK_NAME`): the prefix of every Docker name: `<stack>-edge`, `<stack>-db`,
  `<stack>-postgres`, the compose projects `<stack>-chatwoot` and `<stack>-chatwoot-prod`, and the
  images. Never change it on a running server: the volumes carry it.
- `stack_apps`: every app on the server, in start order, the company's own included.
- `server_host`, `server_dir`: the ssh alias of the server and its folder there.
- `server_extra_paths`: more paths the server needs.

## One recipe naming style

Every app has the same recipe names. A bare name is local dev: `up`, `down`, `logs`. `prod-<name>`
is production: `prod-up`, `prod-update`, `prod-down`, `prod-status`, `prod-logs`. An app that runs
only in production has only the prod- names. `just stack-up` calls `prod-up` on every app, and
`just server deploy <app>` calls `prod-update` on the server.

A company app joins the stack the same way. A pinned image with one compose file:

```just
set allow-duplicate-recipes
import '../hub/just/service.just'
compose := "../hub/secrets/export.sh prod MYAPP_ .secrets.env && docker compose --file compose.yaml" + override + " --env-file .secrets.env"
```

Add its folder to `stack_apps` (`copier update --defaults --vcs-ref=:current: --data stack_apps="..."`) and a `mod` line
to the root justfile.

## Extend Hub Core's recipes

An app's justfile imports Hub Core's file with `set allow-duplicate-recipes` before it. A recipe of
the same name in the app's justfile replaces Hub Core's, and the others still work:

```just
set allow-duplicate-recipes
import '../hub/erpnext/erpnext.just'

site_apps := "erpnext crm payments webshop erpnext_s3_integration hub_erp acme_custom"

# The company's own recipe, next to Hub Core's.
parts-load dir env="dev":
    ...
```

Compose settings go in `<app>/compose.override.yaml`: every compose command of the app reads it
last, so it can add a service, an environment key, a port or a volume.

## Upgrade

```sh
just hub-core-bump 0.11.0
```

It runs `copier update` to the tag `v0.11.0`, which rewrites `hub/` and leaves the company's files
alone, and writes the new `HubCoreVersion` into `Directory.Build.props`. The npm package
and the Chatwoot and ERPNext image builds all read that pin, so the whole stack moves together.
Review the change, commit it, and deploy. Copier needs read access to the Hub Core repo.

Two checks keep it that way, in CI (`just hub-check` runs both):

- `hub/ci/check-version.sh` fails when any part takes another Hub Core version than the pin.
- `hub/ci/check-drift.sh` fails when a file under `hub/` differs from the template at the pin.

## Local Hub Core

`HUB_CORE_LOCAL=1 just chatwoot up` (or `erpnext`) builds from the Hub Core checkout next to this
repo, `../hub-core` (`HUB_CORE_ROOT` names another), with no registry login.
