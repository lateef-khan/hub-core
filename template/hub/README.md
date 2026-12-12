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
| `just/app.just`, `just/service.just`, `just/app-image.just`: the shared recipes of every app | `<app>/justfile`: imports Hub Core's recipes, adds its own, overrides any |
| `<app>/<app>.just`, `<app>/compose*.yaml`: Postgres, Chatwoot, the ERP, Open WebUI, the tunnel | `<app>/compose.override.yaml`: any compose change, merged last |
| `just/stack.just`: `stack-up`, `stack-down`, `stack-status`, `hub-core-bump`, `hub-check` | `justfile`: the root, with a `mod` per app |
| `just/images.just`: `images-release`, CI's build and publish of a release | `.copier-answers.yml`: `_commit`, the one Hub Core pin |
| `server/server.just`: ship the code over ssh and run recipes on the server | |
| `secrets/*.sh`, `secrets/secrets.just`, `secrets/hub.example.env` | `secrets/justfile`, `secrets/company.example.env`: the company's keys |
| `brand/value.sh`: reads one brand key | `brand/brand.env`, `brand/logos/`: the name, logo and links |
| `chatwoot/build.sh`, `desk-setup.sh`, `branding.sh`, `check-hub.sh`, `widget-snippet.sh` | `chatwoot/Dockerfile`, `chatwoot/desk-teams.tsv`, `chatwoot/inboxes.tsv` |
| `erpnext/site.sh`, `build.sh`, `install_apps.py` and `package-overrides.toml` (the apps' Python packages), `nginx/`, `dev/`, `otel.alloy`, `profiles.sh`: the ERP and its Alloy | `erpnext/apps.json`, `erpnext/image/Dockerfile`, `erpnext/agno/Dockerfile` and the company's framework app |
| `postgres/setup.sql` | `postgres/databases.tsv`: one row per app's database |
| `open-webui/open-webui.just`, `compose*.yaml`, `env.sh`, `check.sh`, `terminal-profile.sh`, `ms365-mail-profile.sh`, `tools/`, `filters/`, `skills/` | `open-webui/agents.yaml`, `kb.yaml`, `prompts/`, `voice/`, `tools/`, `filters/`, `skills/`: the agents, the knowledge search, the phone voice, the company's own Open WebUI tools and filters, and its skills |
| `registry/`: the registry logins for the image builds and pulls, `build-image.sh` (the build of a company app's image) and the clean-up of old images | `.github/workflows/deploy.yml`: CI, and the `images` job that publishes a release |
| `erpnext/agno/`: Agno's AgentOS, a service of the ERP app: its `compose*.yaml` | The agents, in the company's ERP app: its `agents` package and `hub_erp_agents` |
| `monitoring/monitoring.just`, `compose.yaml`, `config.alloy`, `env.sh`, `profiles.sh`, `grafana-load.sh`, `dashboards/`, `alerts/`: the server monitoring | `monitoring/compose.override.yaml` |
| `ci/check-drift.sh`, `ci/check-version.sh`, `ci/data_calls.mjs`, `ci/check-names.py`: the kit checks, and the check of the names rule in `conventions/naming.md` | |
| `conventions/`: the shared code conventions. The company's root `CLAUDE.md` must import `hub/conventions/index.md` | `docs/conventions/`: the company's own rules, which add to the shared ones |
| `settings.just`: the copier answers (`STACK_NAME`, the server, the apps) | `.copier-answers.yml` is copier's: change an answer with copier |

## The settings

`settings.just` holds copier's answers. Change one with
`copier update --defaults --vcs-ref=:current: --data <question>=<value>`, then commit. The
`--vcs-ref=:current:` keeps `hub/` at the pin; without it copier moves to the newest tag:

- `stack_name` (`STACK_NAME`): the prefix of every Docker name: `<stack>-edge`, `<stack>-db`,
  `<stack>-postgres`, the compose projects `<stack>-chatwoot` and `<stack>-chatwoot-prod`, and the
  images. Never change it on a running server: the volumes carry it.
- `stack_apps`: every app on the server, in start order, the company's own included.
- `image_registry` (`HUB_IMAGE_REGISTRY`): where the company's images live, the prefix of every image
  name, such as `ghcr.io/<owner>`. Any registry that takes `docker login <host>` works. Keep the
  packages private: the images hold the company's code. No default: copier asks for it. A registry
  that needs a credential helper (AWS ECR) is not supported.
- `image_keep` (`HUB_IMAGE_KEEP`): how many releases of each image the server keeps. Default 3.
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
alone, and writes the new `_commit` into `.copier-answers.yml`. The Chatwoot
and the ERP image builds read that pin, so the whole stack moves together.
Review the change, commit it, cut a release tag, and deploy it ([Cut a release](#cut-a-release)). Copier needs read access to the Hub Core repo.

Two checks keep it that way, in CI (`just hub-check` runs both):

- `hub/ci/check-version.sh` fails when any part takes another Hub Core version than the pin.
- `hub/ci/check-drift.sh` fails when a file under `hub/` differs from the template at the pin.

### Taking the conventions for the first time

The first release with `hub/conventions/` needs two steps by hand, one time. Copier does not do them.

1. Copy the `names` job from Hub Core's `template/.github/workflows/deploy.yml` into the company's
   `.github/workflows/deploy.yml`. Copier never rewrites that file.
2. Add the line `@hub/conventions/index.md` to the company's root `CLAUDE.md`.

## The data call guard

Hub Core's front-end code asks the server only through Hub Core's shared data module, `hub_erp.data`
(`call`, `read`, `act`). `hub/ci/data_calls.mjs` checks that a company's own app does the same. It fails on a
direct `frappe.call`, `frappe.xcall`, `frappe.db.*`, `$.ajax`, `fetch(` or `new QueryClient`. It is the same
file Hub Core's own CI runs, so it moves with each upgrade; never copy it. It needs node and no packages.

Give it the app's front-end folders, from the folder it runs in, and a `--skip` for each folder it must not
read, such as the built pages. Tests (`*.test.js`, `__tests__/`) and `node_modules/` are never read. A job in
`.github/workflows/deploy.yml`:

```yaml
  data-calls:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '24'
      - run: node hub/ci/data_calls.mjs --skip erpnext/image/my_app/my_app/public/built erpnext/image/my_app
```

A call with a real reason to stay direct carries `data-call-ok: <reason>` in a comment on its line, or on a
comment line just above it. The rule and its reasons are in Hub Core's `docs/erp-app/frappe-ui-pages/data-keys.md`.

### Moving from `BRAND_PRIMARY_COLOR`

Older versions wrote `BRAND_PRIMARY_COLOR=oklch(...)` in `brand/brand.env`. Nothing reads it now, and an
upgrade does not change `brand/brand.env`, so change it by hand: delete the `BRAND_PRIMARY_COLOR` line and
add `BRAND_COLOR=#RRGGBB` (see `brand/README.md`). The old starter colour `oklch(0.48 0.16 255.5)` is
`#015BB5`. `hub/chatwoot/oklch-hex.sh` is gone; to turn another OKLCH colour into hex, use a browser or any
colour converter.

### Moving to the Radix theme

The ERP's theme was one `BRAND_COLOR`; now it is two [Radix Colors](https://www.radix-ui.com/colors) scale names,
`BRAND_ACCENT` and `BRAND_GRAY` (see `brand/README.md`). An upgrade does not change `brand/brand.env`, so add the two
lines by hand, for example `BRAND_ACCENT=indigo` and `BRAND_GRAY=slate`, then run `just erpnext setup`. No colour is
carried over: with no `BRAND_ACCENT`, the ERP has its own look. Keep `BRAND_COLOR` for Chatwoot's chat widget, which takes one hex.

### Upgrading Open WebUI

A new Open WebUI version can change the database schema, and Open WebUI changes the schema on its
first start. A schema that moved forward does not move back, and two versions must not run on one
database. So, when a Hub Core update moves Open WebUI to a new version, on a server that runs it:

1. Back up the database first. Open WebUI keeps its data in the shared Postgres server:
   `just postgres backup full`, then `just postgres backups` to see it is there. Write down the UTC
   time now (`date -u '+%F %T+00'`), before step 2.
2. Update every Open WebUI of that database at once: `just open-webui prod-update`. A rolling update
   (old and new side by side, one after the other) is not safe. Hub Core runs one container per
   site, so there is nothing more to do.
3. Run `just open-webui setup` again, so the agents get the settings of the new version. An agent
   that sets `builtin_tools` keeps on only the built-in tools it lists. An agent without that key gets
   every built-in tool its user may use, such as Tool Creation for an administrator. To stop that, give
   the agent `builtin_tools`.
4. To go back, put the server back to the time of step 1, then deploy the older tag. A restore with
   no target replays all the WAL (the log of every change), so it brings back the upgraded schema
   too. The restore puts back the whole Postgres server: every app's database (such as Chatwoot) goes back
   to that time, and you lose what changed after it. Stop every app that uses the server first, with
   its `prod-down`. Then run `just postgres prod-restore target="<time of step 1>"`.

Open WebUI makes at most 256 tool-call rounds for one answer: `open-webui/compose.yaml` sets
`CHAT_RESPONSE_MAX_TOOL_CALL_ITERATIONS`, whatever Open WebUI's own default is. Hub Core does not
turn sub-agents on (`ENABLE_SUBAGENTS` stays off), so their "no limit" defaults do not apply.

DeepSeek: DeepSeek's thinking mode with skills, knowledge and memories works only on a connection
whose Provider is set to "llama.cpp" (Admin Settings, Connections). That setting is for an OpenAI-compatible
connection on chat completions: it makes Open WebUI send an earlier reply's reasoning back as `reasoning_content`,
which DeepSeek's API requires. A connection whose API type is Responses sends a saved reply's reasoning back as Responses
items, not as `reasoning_content`, so a DeepSeek model on a Responses connection does not need the Provider.
Setup does not set a connection's Provider.

## The images

Every image the server runs is built by CI. The server only downloads them, and never builds. Your
laptop builds them, only for local dev. Postgres is Hub Core's image, `ghcr.io/lateef-khan/hub-postgres`
(`postgres-image/` in Hub Core): Hub Core's release workflow builds it at the Hub Core version, and
`just postgres up`, `prod-up`, `prod-update` and `prod-restore` download the one at your pin
(logged in to `ghcr.io` with the Hub Core keys only, like the `hub-agents` image) and compose only runs it.
`prod-update` then deletes the server's older `hub-postgres` images past `image_keep`, except one a
container uses. To try a change to Hub Core's `postgres-image/`, run `HUB_CORE_LOCAL=1 just postgres up`
next to a Hub Core checkout: it builds that folder under the same name, with no login. Only local dev
builds it: `prod-up`, `prod-update` and `prod-restore` refuse `HUB_CORE_LOCAL=1`, because the server
never builds.

Open WebUI is Hub Core's image too, `ghcr.io/lateef-khan/hub-open-webui` (`open-webui-image/` in Hub
Core): the stock Open WebUI plus LiteLLM, so the doc router needs no download when Open WebUI starts.
`just open-webui prod-up` and `prod-update` download the one at your pin like `hub-agents`, and
`prod-update` deletes the server's older `hub-open-webui` images that no container uses.

A company that needs more in its Postgres server (an extension, a tool) adds its own layer,
`postgres/Dockerfile`, on Hub Core's image at the pin:

```dockerfile
ARG HUB_CORE_VERSION
FROM ghcr.io/lateef-khan/hub-postgres:${HUB_CORE_VERSION}
```

With that file, Postgres is a company image like Chatwoot's: `just images-release` pulls
`hub-postgres` with Hub Core's key, then builds, labels and pushes
`<image_registry>/<stack>-postgres:<release>` on it and cleans up old versions. The server's
`prod-up`, `prod-update` and `prod-restore` pull that image by the release in `RELEASE` with the
company's key (and refuse a ref that is not a release tag), and `just postgres up` builds it on a
laptop on the downloaded `hub-postgres`. Without the file, the server pulls `hub-postgres` itself.

The Chatwoot and ERP images are the company's, and so is any image of a company app (below). Each app
has one build definition, a plain `docker build` that needs no secrets and no compose file:
`hub/chatwoot/build.sh` and `hub/erpnext/build.sh` (the base image first, then the company's on top;
the base is tagged with the hash of its inputs, so a new `apps.json`, framework tag or frappe_docker pin
builds it again). Local dev (`just <app> up`) and CI run the same script. Compose only runs an image:
it takes the name from `HUB_APP_IMAGE`, which is `<image_registry>/<stack>-<app>:<tag>`, and never
builds or pulls. The tag is `local` for the laptop's build, the release for CI, and the release in
`RELEASE` on the server. With Agno, the ERP's build makes a second image, `<image_registry>/<stack>-erpnext-agno`,
from the agents of the new ERP image ([Agno](#agno)).

The build needs Docker's buildx plugin (`docker buildx version`; on Ubuntu,
`sudo apt install docker-buildx`). Without it, `build.sh` stops at once and says so.

### Cut a release

A release is a git tag on the company's repo, such as `v2026.11.1` (`vYYYY.MM.N`, then `v2026.11.2`
for the next one that month). Cut it from `main`, after CI is green. Never move or reuse a tag.
Pushing the tag runs the `images` job of `.github/workflows/deploy.yml`, which runs
`just images-release 2026.11.1`:

- It builds each company image, tags it `<image_registry>/<stack>-<app>:2026.11.1`, and pushes it.
  An image whose tag is already in the registry is skipped, so a re-run of a tag builds only what is
  missing and never overwrites a release.
- Each image has the labels `org.opencontainers.image.version`, `org.opencontainers.image.revision`
  (the commit), `org.opencontainers.image.source` (the repo, from the CI environment: on GHCR it
  links the package to the repo) and `hub-core.version`.
- The ERP base image is tagged `base-<first 12 of the inputs hash>`, not with the release. It is
  pulled from the registry when it is there, and built and pushed when it is not (15-30 minutes), so
  most releases do not rebuild it.
- Then it deletes old versions in the registry: every release past the newest 5 (the one just built
  stays) and every ERP base that no kept image starts from. It never deletes an untagged
  version, because that can be a part of a kept image. Each build is one manifest (no provenance
  or SBOM), so a release is one tagged version. This works through GitHub's package API, so it runs only when `image_registry` is on `ghcr.io`; for another
  registry, delete old versions yourself.

It logs in twice, one after the other, because Docker keeps one login per host. First
`HUB_CORE_PACKAGES_USER` and `HUB_CORE_PACKAGES_TOKEN`, the company's read-only key to Hub Core's
packages, pull Hub Core's `hub-chatwoot` and `hub-erp` images at the pin (`hub-agno` for a stack with
Agno, and `hub-postgres` for a company Postgres layer). Then `IMAGES_REGISTRY_USER` and
`IMAGES_REGISTRY_TOKEN` (a token that writes and deletes the company's packages) build on those local
copies, push, and clean up. The keys come from the environment: `deploy.yml` takes the Hub Core key
from the repo secrets `HUB_CORE_PACKAGES_USER` and `HUB_CORE_PACKAGES_TOKEN`. For the company's, when
`image_registry` is on `ghcr.io`, it takes the workflow's `GITHUB_TOKEN`, so no secret is needed. A
company registry on another host sets the repo secrets `IMAGES_REGISTRY_USER` and
`IMAGES_REGISTRY_TOKEN` to its key for that host, and `deploy.yml` takes those instead. If CI itself is down, run `just images-release 2026.11.1` from a
laptop with the same four variables set: it is the same recipe and the same tags. Hub Core keeps the last 10 versions of its
own `hub-*` images, so take a newer Hub Core release (`just hub-core-bump`) before the one you pin is
10 releases old.

### Add an image to a company app

A company app that needs an image of its own, such as a small service built from a Dockerfile in its
folder, joins `just images-release` with three things in its `<app>/justfile`:

```just
set allow-duplicate-recipes
import '../hub/just/service.just'
import '../hub/just/app-image.just'

# CI and `just <app> up` build the image with this. The Dockerfile and its context are this folder.
_build-script:
    ../hub/registry/build-image.sh .

prod-up: _edge _pull
    {{compose}} up --detach --wait --wait-timeout 300

prod-update: _edge _pull
    {{compose}} up --detach --wait --wait-timeout 300
    just _prune-images
```

`app-image.just` is what marks the app: `just images-release` builds, labels, pushes and cleans up
the image of every app of `stack_apps` that imports it, as it does for Chatwoot and the ERP. The image is
`<image_registry>/<stack>-<app>:<release>`. The app's compose file runs it as
`image: ${HUB_APP_IMAGE}` with `pull_policy: never`; `_pull` downloads the release's image
(and refuses a ref that is not a release tag) and `_prune-images` removes the older ones on the server.
`build-image.sh <context> [docker build argument ...]` is a plain `docker build` with the labels and the
tag; give it `--file` or `--build-arg` when the image needs them. An app that needs more than one
Dockerfile writes its own `_build-script`, as Hub Core's Chatwoot does. An app with a stock image
(`hub/just/service.just` only) has no build and is skipped.

### Deploy a release

From the laptop, with the tag checked out or named:

```sh
just server deploy chatwoot v2026.11.1
just server deploy erpnext v2026.11.1
```

`just server sync` ships the code at that tag and writes `RELEASE` (`2026.11.1`) next to `DEPLOYED`.
On the server, `prod-up` and `prod-update` read `RELEASE`, log in to the company's registry, and
`docker pull` the image.

Every deploy ships a release tag, also for an app with a stock image, so `just server deploy`,
`sync` and `setup` refuse any other ref (a branch, a commit with no release tag, a tag that is not
`vYYYY.MM.N`) with "No image for this ref. Cut a release tag." The check runs first, before the server
is touched: its files, `DEPLOYED` and `RELEASE` stay as they were. Local dev does not ship, so it is
not affected. The first start of a new server is `just server setup v2026.11.1`, then each app's
`prod-up`.

`erpnext prod-update` takes a backup (`bench backup --with-files`, the `backup` recipe) before the
migrate. After the new release answers, each `prod-update` deletes the server's images of that app
past the newest `image_keep` releases, except an image a container uses. Nothing else is removed.

Roll back by deploying the older tag (`just server deploy chatwoot v2026.11.0`). The older image is
usually still on the server, and otherwise in the registry. The framework cannot migrate down: after an
ERP schema change, also restore the backup that `prod-update` took before the migrate.

### Registry logins

`hub/registry/with-registry.sh` logs in for a build, a release or a pull, and out again. Hub Core's
host, `ghcr.io`, takes `HUB_CORE_PACKAGES_USER` and `HUB_CORE_PACKAGES_TOKEN`. The company's host, the
part of `image_registry` before the first `/`, takes `IMAGES_REGISTRY_USER` and
`IMAGES_REGISTRY_TOKEN`. Docker keeps one login per host, and both hosts can be `ghcr.io`, so each
command logs in to one host only. Whatever reads Hub Core's images (`hub-postgres`, `hub-agents`, `hub-open-webui` and
the builds' `hub-chatwoot` and `hub-erp`) uses Hub Core's host (`--hub-core-only`), and whatever pulls or
pushes the company's images uses the company's host (`--company-only`). A key missing from
`secrets/<env>.env` is read from the environment, which is how CI passes them.

A company needs one read-only key to Hub Core's packages: a classic token with `read:packages` only.
Put it in two places, as `HUB_CORE_PACKAGES_USER` and `HUB_CORE_PACKAGES_TOKEN`: the repo's Actions
secrets, for CI, and the server's `secrets/prod.env`. With `image_registry` on `ghcr.io`, CI needs no
other key: the workflow's `GITHUB_TOKEN` writes the company's packages.

## Server monitoring

The `monitoring` app watches the server and tells you when something goes wrong, so you do not have
to log in and look. It is off until the company picks it. It runs two containers on the server:

- Grafana Alloy (`grafana/alloy`). Each minute it reads the host (CPU, memory, disk space, disk
  reads and writes, network), every container (running or not, restarts, CPU, memory) and the
  error lines the containers write, and sends them to the company's Grafana Cloud over OTLP.
- The SMART exporter (`prometheuscommunity/smartctl-exporter`). It reads each drive's own health
  report (SMART) for Alloy. On a virtual server whose disks have no SMART data, turn it off with
  `MONITORING_SMART=false`.

Both see the whole host, so both run privileged: Alloy reads `/proc`, `/sys`, the cgroups and the
Docker and containerd sockets (read-only), and the SMART exporter opens the drives. They share the
host's network and listen on its loopback only (Alloy on `127.0.0.1:12345`, the exporter on
`127.0.0.1:9633`). The apps' own traces do not go through it: they go to the ERP
("Send the apps' traces to the ERP" below).

In Grafana Cloud you get one dashboard, "Hub Core server" (folder Hub Core), with the server, the
disks, the drives, the containers, the error lines and the database backups. You also get these
alerts, by email or in a Google Chat space:

| Alert | Fires when |
| --- | --- |
| A disk is over 80% full | a disk has been over 80% full for 5 minutes |
| A drive reports a failed health check | a drive's SMART health check fails |
| An NVMe drive reports a critical warning | an NVMe drive reports low spare space, heat, read-only mode or wear |
| A drive reports media errors | a drive found new read or write errors in the last day |
| A container is down | a container that ran in the last day has been gone for 5 minutes |
| A container keeps restarting | a container started more than 2 times in 15 minutes |
| A container writes errors | a container wrote more than 10 error lines in 10 minutes |
| The last database backup is older than 1 day | no backup finished in 25 hours (only with the `postgres` app) |
| The server stopped sending | Grafana Cloud has had nothing from the server for 10 minutes |

"A container is down" leaves out a container that runs once and stops: one from `docker compose
run`, and a service with the label `hub-core.run-once: "true"`, such as Chatwoot's and the ERP's
migrations. Give a company service that runs once the same label in its compose file. The alert
ends by itself a day after the container stopped; silence it in Grafana when you stopped one on
purpose. The backup alert reads the backup container's log line "backup command end: completed
successfully", so it also fires while backups are off (`POSTGRES_SERVER_S3_ENDPOINT` empty).

### Turn it on

1. Pick the app. A new stack picks `monitoring` when copier asks for the apps. A stack that runs
   already adds it to both answers, keeping its other apps, at its current pin:

   ```sh
   copier update --defaults --vcs-ref=:current: \
     --data 'apps=["postgres", "chatwoot", "erpnext", "open-webui", "cloudflared", "monitoring"]' \
     --data stack_apps="postgres chatwoot erpnext open-webui cloudflared monitoring"
   ```

   Copier writes `hub/monitoring/` and the starter `monitoring/`. The root `justfile` is the
   company's, so add the line `mod monitoring` to it yourself. Run `just secrets tidy prod` to add
   the new keys to `secrets/prod.env`.
2. The sign-in. Alloy sends with `MONITORING_OTEL_ENDPOINT`, `MONITORING_OTEL_USERNAME` and
   `MONITORING_OTEL_PASSWORD`, the monitoring app's own keys. While the endpoint is empty, monitoring
   stays off: `prod-up` refuses and names the key. Another app that sends to the same Grafana Cloud
   has its own keys; set the same values in both. The token must be allowed to write metrics and
   logs (`metrics:write`, `logs:write`): Grafana Cloud > your stack > OpenTelemetry > Configure
   makes one.
3. Where the alerts go: `MONITORING_ALERT_EMAILS` (addresses separated by `;`),
   `MONITORING_ALERT_GOOGLE_CHAT_URL` (a Google Chat space's incoming webhook), or both.
4. The loader's key: `MONITORING_GRAFANA_URL` (`https://<stack>.grafana.net`) and
   `MONITORING_GRAFANA_TOKEN`, a Grafana service account token with the role Editor
   (Administration > Users and access > Service accounts). Grafana's API does not take the OTLP
   token, so this is a second key. Only `grafana-load` reads it.
5. Ship and start it, then load the dashboard and the alerts:

   ```sh
   just server secrets
   just server sync v2026.11.1
   just server run monitoring prod-up
   just monitoring grafana-load
   ```

`grafana-load` runs from the laptop (it needs `curl` and `jq`) and is safe to run again: it makes
the folder Hub Core, the contact point "Hub Core <stack>", the rule group `<stack>` and the dashboard,
and each run replaces what the last one loaded. Run it again after a Hub Core upgrade, or after you
change where the alerts go. You can change a rule in Grafana, but the next run puts Hub Core's back.
Each stack has its own rules, so several stacks can share one Grafana Cloud. Without the API key,
import `hub/monitoring/dashboards/server.json` by hand (Dashboards > New > Import); the alerts need
the loader.

Only two kinds of log line leave the server: an error line, and the backup's line "backup command
end: completed successfully". A line is an error by its level: `level=error` or a JSON `"level"`,
`"lvl"` or `"severity"` of error; else a level word before the message, such as `ERROR` after the
time or `[error]`; the levels error, fatal, panic, critical, alert and emergency count. A line with
no level counts when it says `error`, `fatal` or `panic`, or starts or ends a Python traceback. So
an info or warn line that only carries an `error=` field stays on the server, and so does a request
log line. A container from `docker compose run` sends none, because a setup run can print API keys.
All other lines stay on the server: read them with the app's `prod-logs`. `hub/monitoring/config.alloy`
says the rule in full.

Each series carries the label `stack=<stack>`, and each log line the labels
`service_namespace=<stack>` and `service_name=<container>`: in Grafana's Explore, the logs of one
container are `{service_namespace="<stack>", service_name="<container>"}`.

## Send the apps' traces to the ERP

The stack's own programs, the hub program, Open WebUI and Agno, can put their traces on the ERP's Traces page.
They send them to the ERP app's own Alloy, which hands them to the ERP; the ERP cleans them with its privacy
rules and keeps them with its own spans (Hub Core's `docs/erp-app/traces-outside.md`). The monitoring app has
no part in it: it watches the server only. Hub Core does not choose where the apps send: each app's endpoint
key can also name Grafana Cloud's OTLP gateway or any OTLP/HTTP collector, and an empty one sends nothing.

1. Set `ERPNEXT_OTEL_RECEIVER=true`. The ERP app then runs its Alloy, `otel`, on the stack's edge network.
   The apps' containers reach it at `http://erp-otlp:4318` (OTLP/HTTP). It publishes no port and the tunnel has
   no route to it, so nothing outside the server reaches it. It takes traces; metrics are taken and dropped.
2. Point the apps at it: `OPENWEBUI_OTEL_ENDPOINT=http://erp-otlp:4318` for the hub program and Open WebUI,
   and `AGNO_OTEL_ENDPOINT=http://erp-otlp:4318` for Agno, with their `_USERNAME` and `_PASSWORD` empty.
3. Ship the keys, start the ERP's Alloy with setup's new key, and restart the apps:

   ```sh
   just server secrets
   just server run erpnext prod-up
   just server run open-webui prod-up
   ```

   `prod-up` runs `just erpnext setup prod`, which makes the trace sender, the ERP user Alloy signs in as, writes
   its key to `ERPNEXT_OTEL_AUTH` in the server's `secrets/prod.env`, and restarts `otel` with it. Pull that file
   back after it with `just server secrets-pull`, so the next `just server secrets` keeps the key.

To go back, set `ERPNEXT_OTEL_RECEIVER` empty and the apps' endpoints back, run `just server secrets`, then
`prod-down` and `prod-up` for erpnext and `prod-up` for the apps. Setup turns the trace sender off. While the ERP's
Alloy is off, an app that still points at it loses its traces.

## Agno

Agno's AgentOS (<https://docs.agno.com/>) runs as a service of the ERP app: the `agno` service of the ERP's compose
project, from the files in `hub/erpnext/agno/`. It is off until the company picks `agno`, which needs `erpnext` and
`postgres`. There is no `agno` app folder and no `just agno`: `just erpnext` runs it.

- **Its image is the company's, built with the ERP's.** After the ERP image, `hub/erpnext/build.sh` builds
  `<image_registry>/<stack>-erpnext-agno:<tag>` from `erpnext/agno/Dockerfile`: Hub Core's `hub-agno` image at
  the pin, plus the agents of the company's ERP apps. Copier writes that file once; then it is the company's, a few
  lines that call the image's `hub-agno-agents` script (Hub Core's `agno-image/README.md`), and the company may add
  its own. In the new ERP image, with no network, the build runs
  `python -m hub_erp.ai_agents.export`, which reads `hub_erp_agents` from each app of `site_apps` and takes each such
  app's `agents` package and the `agents` group of its `pyproject.toml`. It installs that group with Hub Core's Agno
  lock as constraints, so an agent cannot move Agno's pins. Then, with no network, it checks the agents' imports and
  builds the AgentOS app. A bad entry, an import of ERP code, or an agent that does not build stops the build.
- **One release deploys both.** `just images-release` pushes the Agno image next to the ERP image, and
  `prod-up` and `prod-update` pull both. So the ERP's list and Agno's code always match.
- **Only the stack reaches it.** It has no port and no tunnel route. The ERP's backend, nginx and workers reach it at
  `http://agno:7777` on the ERP project's small internal `agno` network. It is not on the project's default network,
  so it cannot reach the ERP's database or Redis. It joins the edge network to reach the ERP's MCP, the ERP's
  Alloy and the mail server, and the Postgres network for its own database and role.
- **It signs in only what the ERP signed:** a run note, checked with the ERP's public key,
  `AGNO_JWT_VERIFICATION_KEY`, which `just erpnext setup` writes. The ERP's Ask AI chat and its agent runs (Hub Core's
  `docs/agno/erp-jobs.md`) are its callers.
- **`just erpnext up`, `prod-up` and `prod-update` start it** after the ERP is up, with the key of each agent that
  sends one, `ERPNEXT_AGENT_AUTH_<AGENT>`. They stop and name a missing key. `just erpnext logs` shows its log. Its
  settings are the `AGNO_` keys of `secrets/<env>.env` (Hub Core's `docs/secrets/agno.md`).

What the image does is in Hub Core's `agno-image/README.md`.

### Turn it on

A new stack picks `agno`, with `postgres` and `erpnext`, when copier asks for the apps; `just secrets init`
makes its prod database URL. A stack that runs already:

1. Add it to the apps, keeping the others, at the current pin. `stack_apps` does not change: Agno is not an app
   of its own.

   ```sh
   copier update --defaults --vcs-ref=:current: \
     --data 'apps=["postgres", "chatwoot", "erpnext", "open-webui", "agno", "cloudflared"]'
   ```

2. Copier writes `hub/erpnext/agno/`, `erpnext/agno/Dockerfile` and `hub/agents/`. It never rewrites the
   company's own files, so add this row (tab-separated) to `postgres/databases.tsv` yourself:

   ```text
   AGNO_DATABASE_URL	postgres://agno:agno@postgres:5432/agno
   ```

   And add this line to the root `justfile`, for the `just agents` recipes ([Write an agent](#write-an-agent)):

   ```just
   mod agents 'hub/agents/agents.just'
   ```

   Copier also keeps the company's `erpnext/image/Dockerfile`. If it still installs `apps/hub_erp` with
   `--no-deps`, the ERP image has no `agno` package and every agent run fails. Install the apps with the ops kit's
   recipe, as Hub Core's `docs/erp-app/upgrading.md` says.

3. Run `just secrets tidy dev` and `just secrets tidy prod` to add the `AGNO_` keys. In
   `secrets/prod.env`, set `AGNO_DATABASE_URL` to `postgres://agno:<openssl rand -hex 24>@postgres:5432/agno`.
4. `just erpnext up` builds both images and starts Agno. On the server, cut a release, then ship it. `prod-up` of
   Postgres makes the role and the database. The ERP's setup on the server writes `AGNO_JWT_VERIFICATION_KEY` into
   the server's `secrets/prod.env`, so pull that file back after it:

   ```sh
   just server secrets
   just server sync v2026.12.1
   just server run postgres prod-up
   just server run erpnext prod-up
   just server secrets-pull
   ```

### Move from the agno app

Before this release, Agno was an app of its own, `agno/`, with its agents in `agno/agents/`. A stack that ran it
moves once. Agno's data stays in its Postgres database; only its container moves into the ERP's compose project.

1. Move each agent of `agno/agents/` into the ERP app, and list it in `hub_erp_agents` ([Write an agent](#write-an-agent)).
2. On the server, stop the old Agno while its recipes are still there: `just server run agno prod-down`.
3. Take out the line `mod agno` of the root `justfile`, add the line `mod agents 'hub/agents/agents.just'`, and
   delete the `agno/` folder.
4. Take the release with `agno` out of `stack_apps` (`just hub-core-bump` keeps the old list), then check it:

   ```sh
   copier update --defaults --vcs-ref v<version> --data stack_apps="postgres chatwoot erpnext open-webui cloudflared"
   hub/ci/check-version.sh
   ```

5. Commit, cut a release, and deploy it: `just server run erpnext prod-update` pulls both images and starts Agno on
   the same database.
6. Nothing uses the `<stack>-ask-ai` Docker network any more. Remove it on the server: `docker network rm <stack>-ask-ai`.

### Write an agent

An agent lives in the company's ERP app: one package of the app's `agents` package, such as
`erpnext/image/acme_custom/acme_custom/agents/order_reader/`, in plain Agno code
(<https://docs.agno.com/agents/building-agents>). Its `__init__.py` sets `AGENT`, an Agno `Agent`, or `WORKFLOW`, an
Agno `Workflow`. Its `id` is the agent's name. `just agents new acme_custom order-reader` writes a new one and its
test, and prints its `hooks.py` entry ([The agents recipes](#the-agents-recipes)):

```python
from agno.agent import Agent
from hub_agno import company_model, erp_tools

AGENT = Agent(
    id="order-reader",
    name="Order reader",
    model=company_model(),
    instructions=(
        "Read the customer's orders, then answer. "
        "When the person says 'this' or 'this record', read the record of the page they have open "
        "(it is in your context) with your ERP tools."
    ),
    tools=[erp_tools(["list_documents", "get_document"])],
)
```

The app's `hooks.py` lists it, and the ERP knows it by that entry (Hub Core's `docs/erp-app/ai-agents.md`):

```python
hub_erp_agents = [
    {"name": "order-reader", "module": "acme_custom.agents.order_reader", "kind": "agent"},
]
```

The app must be in `site_apps` of `erpnext/justfile`: the build reads only those apps. The agent's code runs in
Agno, not in the ERP, so it imports no ERP code: not `frappe`, not the ERP's apps, and not its own app outside
`agents`. It reaches the ERP only through its tools. The build stops on such an import, and names the file and the
line. The agent's own Python packages go in an optional group of the app's `pyproject.toml`, which the ERP image
does not install:

```toml
[project.optional-dependencies]
agents = ["rapidfuzz"]
```

Its tests go in its package's `__tests__/`, in files named `test_<thing>.py`, as `unittest` test cases; the Agno
image leaves them out. They run in the Agno image, not in the ERP's: `just agents test`. `fake_model("Done.")` of
`hub_agno` is a fake of the company's model that answers each call with the next of its answers. The ERP's own test
runners must not collect them, because the ERP image has no `agno`:

- The app's pytest: add `addopts = "--ignore-glob=*/agents/*"` to `[tool.pytest.ini_options]` in its
  `pyproject.toml`. `just agents new` says so when it is missing.
- `bench run-tests --app <app>` walks every folder of the app. Run the ERP's tests with `--module` instead.

What the image adds, `hub_agno`, and the rules it checks are in Hub Core's `agno-image/README.md`:

- `company_model()` is the company's model: the OpenAI-compatible servers a System Manager lists on the ERP's
  AI Settings page, tried in order, with the effort of the agent's AI Agent record (Hub Core's
  `docs/erp-app/ai-settings.md`). The model keys live only there. `just erpnext setup` writes Agno's own key for
  reading them, `AGNO_ERP_SIGNING_KEY`.
- `erp_tools(["list_documents", "get_document"])` gives the agent those tools of the ERP. The agent reads
  the ERP as its own user (Hub Core's `docs/erp-app/ai-agent-users.md`). The agent file never names the ERP's
  address or key: they reach the stack's ERP, or `AGNO_ERP_MCP_URL` when it is set.
- `outlook_mail_tools(["list-shared-mailbox-folder-messages"])` gives the agent those tools of Hub Core's
  Microsoft 365 mail server for Outlook, and `Mailbox` lets a workflow step write to the mailbox in code. Copy
  `OPENWEBUI_MS365_MAIL_API_KEY` into `AGNO_MS365_MAIL_API_KEY` (Hub Core's `agno-image/README.md`, "The Outlook
  mail server").
- The company's own tools go in the `agents` package too, such as `agents/tools/`, as plain Agno toolkits. An agent
  lists them next to Hub Core's built-in ones.
- A secret of the company's own, `AGNO_<NAME>` in `secrets/<env>.env`, reaches the agents as the
  environment variable `<NAME>`.

Then `just erpnext up`: it builds both images, runs setup, which makes the agent's ERP user, its AI Agent record and
its key `ERPNEXT_AGENT_AUTH_<AGENT>`, and starts Agno with that key. On the server, the agent ships with the release
that has it.

### The agents recipes

`just agents` works on the agents in `erpnext/image/<app>/<app>/agents/` of the apps of `site_apps`. `test`, `check`
and `dev` run the Agno image that `just erpnext up` builds, so run that once first.

| Recipe | What it does |
| --- | --- |
| `just agents new <app> <name> [agent\|workflow]` | Writes `agents/<package>/__init__.py`, an `AGENT` or a `WORKFLOW` with the id `<name>` on `company_model()`, its test `agents/<package>/__tests__/test_<package>.py` (a run on `fake_model`), and `agents/__init__.py` when it is missing. The package is the name with `_` for `-`. It prints the `hub_erp_agents` entry to add: it never changes `hooks.py` |
| `just agents test [app]` | Runs every `agents/**/__tests__/test_*.py` of each app, or of one, in the Agno image with no network. `company_model()` builds with no setting, so a test needs no model key |
| `just agents check` | Checks the agents of `erpnext/image/` as the build does, with no network and no image build: the export in the ERP image, with the apps' folders as they are now, then the import check and `app.check` in the Agno image. A package new to the `agents` group reaches the image with the next `just erpnext up` |
| `just agents dev` | Needs the local ERP: `just erpnext up`. Stops the `agno` service and runs it in its place with each app's `agents/` folder mounted, under `uvicorn --reload`: a saved change is served about 2 s later. The ERP reaches it at `http://agno:7777`, as always, with the agents' keys. A new entry, or a change to `hooks.py` or to the `agents` group: `just erpnext up`, then `dev` again. Ctrl-C stops it and starts the built image again |
| `just agents intent-train <examples> <out> [iterations] [held_out]` | Trains an intent router's model from a JSONL of `{"text", "label"}` lines, in the training image of `hub/agents/intent-training/` with no network. `<out>` gets `model.onnx`, `tokenizer.json`, `head.json` and `held_out.jsonl`, the lines it did not train on. Paths are from the folder you run it in |
| `just agents intent-eval <folder> <model> [show\|write]` | Scores `<model>/held_out.jsonl` with the router's own classifier in the Agno image and prints each intent's thresholds; `write` puts them into `<folder>/intents.yaml` |
| `just agents intent-model-image <folder> <models> <image>` | Checks `<folder>` with the models of `<models>` (`intent/`, maybe `yes_no/`), then builds `<image>`: `FROM scratch`, the three files of each at `/intent/` and `/yes_no/`. It holds the company's models: push it by hand, to a private registry only |

Agno's docs warn against a reload with MCP tools (<https://docs.agno.com/agent-os/mcp/tools>): uvicorn's reload
starts a new process for each change, and the agents connect to the ERP again with their keys. Keep it to a laptop.

The ERP's Ask AI chat can talk to any agent that `hub_erp_agents` lists. `just erpnext setup <env>` connects the
chat. An admin picks who may use each agent: the Ask AI Roles of its AI Agent record. To offer one agent first, give
its `hub_erp_agents` entry `"chat": True` (one agent, not a workflow). The agent reads and lists only what both its
own role and the person who asks may read (Hub Core's `docs/erp-app/ask-ai/agno.md`).

To move an agent from Open WebUI, give its `hub_erp_agents` entry the same name as in `open-webui/agents.yaml`: it
keeps its ERP user, role, rights and key. It may stay in both while it moves, as one agent with one key; take it out
of `agents.yaml` when the move is done. `just erpnext agent-key-rotate` restarts Agno with the new key; then run
`just open-webui setup <env>`.

## Local Hub Core

`HUB_CORE_LOCAL=1 just chatwoot up` (or `erpnext`) builds from the Hub Core checkout next to this
repo, `../hub-core` (`HUB_CORE_ROOT` names another), with no registry login.
