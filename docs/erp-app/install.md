# Install it in the ERP image

Hub Core ships this app as a small files-only image on GitHub's image registry (GHCR),
`ghcr.io/lateef-khan/hub-erp:<version>`, one tag for each release. `<version>` is the release tag
without the leading `v`: tag `v1.2.0` makes `hub-erp:1.2.0`. The image is `FROM scratch`: it holds the
app's source at `/hub_erp` and nothing else. It is not a base image. The company's ERP image
starts from its frappe_docker build, and copies the app in.

Hub Core is private, so the registry needs a login. Use a classic personal access token with
`read:packages`, the same token that reads the `hub-chatwoot`
image:

```sh
echo "$HUB_CORE_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
```

The company's ERP Dockerfile, after frappe_docker's image and before the company app:

```dockerfile
# Which Hub Core release to take (for tag v1.2.0, 1.2.0): one with a hub-erp image, and the same
# version as the Hub's packages. Hub Core is private, so pulling the image needs a login.
ARG HUB_CORE_VERSION=unset
# registry (default) or local
ARG HUB_ERP_SOURCE=registry

# Both sources give the same files: /hub_erp.
FROM ghcr.io/lateef-khan/hub-erp:${HUB_CORE_VERSION} AS hub-erp-registry

FROM scratch AS hub-erp-local
COPY --from=hub-core hub_erp /hub_erp

FROM hub-erp-${HUB_ERP_SOURCE} AS hub-erp

# The company's frappe_docker image: the framework and apps in its apps.json. hub_erp requires webshop, which
# requires payments, so apps.json lists both (on their version-16 branches), after erpnext.
FROM frappe

# tesseract, a program (not a Python package), for the Exploded View import to read the callout numbers.
USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
USER frappe

COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/hub_erp
# hub_erp's Python packages the framework lacks: Avalara's SDK, for the tax service's Avalara provider, pybreaker, the
# circuit breaker of the address services, and DuckDB, for the nightly job-events ship (hub_erp/job_events/parquet.py).
# The same versions as hub_erp's pyproject.toml.
RUN ./env/bin/pip install --no-cache-dir "Avalara==26.10.1" "pybreaker==1.4.1" "duckdb==2.0.1"

# The company app, which names hub_erp in required_apps.
COPY --chown=frappe:root acme_custom apps/acme_custom
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/acme_custom

# frappe_docker wrote sites/apps.txt and built the assets before these apps were here. List every app
# again, and run the framework's asset build per new app: it links the app's public folder into assets/.
# The assets live in /home/frappe/frappe-bench/assets, and the entrypoint links sites/assets to them on
# every start, so link it the same way for the build.
RUN ls -1 apps > sites/apps.txt \
    && ln -s /home/frappe/frappe-bench/assets sites/assets \
    && (cd apps/hub_erp && npm ci --omit=dev --ignore-scripts --no-audit --no-fund) \
    && ESBUILD_TARGET=es2020 bench build --app hub_erp \
    && bench build --app acme_custom \
    && rm sites/assets
```

The `npm ci` line and `ESBUILD_TARGET=es2020` are for the Item Explorer page's grid (see [Item Explorer](item-explorer.md#item-explorer)): without
them the bundle does not build. The ops kit's image Dockerfile has both. The same `bench build --app hub_erp` builds the
Field Service page (see [Service: Field Service](service/field-service.md#service-field-service)): `yarn` and network must be there, as they are in frappe_docker's image.

Build it with the version:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> .
```

Then install the company app on the site. It brings `hub_erp` with it:

```sh
bench --site <site> install-app acme_custom
```

To take a newer Hub Core release, change `HUB_CORE_VERSION`, rebuild, and run `bench --site <site>
migrate`.

## PDFs and Chromium

The framework 16 makes a PDF from a print format whose PDF generator is Chrome with Chromium. The framework's
documentation ([PDF generation](https://docs.frappe.io/framework/user/en/printing/pdf-generation))
says where it gets the browser: it is "downloaded into the bench's `chromium` folder the first time it
is needed, or ahead of time with `bench setup-chrome`", and for a server that cannot download, "set
`chromium_path` in `common_site_config.json` to an installed Chromium". In code, `find_or_download_chromium_executable`
(`frappe/utils/print_utils.py`) uses `chromium_path` from the common site config when it names a program
(`shutil.which`), and only then looks in the `chromium` folder and downloads.

The downloaded build needs system libraries (libatk-bridge) that frappe_docker's image does not have. It never
starts, and the PDF comes out with 0 pages. frappe_docker's production Containerfile installs the
right browser, `chromium-headless-shell` (`ARG INSTALL_CHROMIUM=true`), but it does not set `chromium_path`.

So Hub Core sets it. The `configurator` service of the ops kit's `compose.yaml` runs on every `up` and every
`prod-update`, and writes `chromium_path` = `/usr/bin/chromium-headless-shell` into `sites/common_site_config.json`,
for every site on the bench. It writes it only when that program exists in the image and the key is empty: a
`chromium_path` a company set itself stays. The company image's Dockerfile runs `chromium-headless-shell --version`,
so a build that left the browser out, or one that cannot start, stops at once and not at the first PDF. The test
site's image (`erp-app/test-site`) does the same.

A company that builds its own image outside the ops kit needs the same two things: `chromium-headless-shell`
installed (leave `INSTALL_CHROMIUM` on), and `bench set-config -g chromium_path /usr/bin/chromium-headless-shell`.

Hub Core sets Print Settings > PDF Generator to "chrome" once; see [Site defaults](site-defaults.md).

## Live updates and the framework 16.54

A new comment, a changed document and a progress bar show on an open ERP page through the framework's
realtime server (socket.io). Without it they show only after a refresh.

The framework's realtime server refuses a browser whose `Host` and `Origin` host names differ ("Invalid origin"). frappe_docker's
nginx template sends `Host $host`, the address the visitor typed, and builds `Origin` from `FRAPPE_SITE_NAME_HEADER`.
That variable's default is `$host`, so they agree, but only for a site named after its domain (frappe_docker's
[environment variables](https://frappe.github.io/frappe_docker/02-setup/04-env-variables.html) say to set it "when
accessing by IP or need explicit site name"). The ops kit names the site `erp` and sets `FRAPPE_SITE_NAME_HEADER` to
`erp`, so the two never agreed. The same trouble is known on the
[framework forum](https://discuss.frappe.io/t/sitename-different-than-hostname-in-docker-setup/61233).

Then the realtime server asks the framework who the user is. Before the framework 16.54 it called the `Origin` address itself, with no site
name, so the address had to be reachable from inside Docker and lead to the right site. A public name can fail (a
tunnel, a login page such as Cloudflare Access, no route out), and a fixed internal name breaks a company with two sites
on one bench. The framework 16.54 ([frappe/frappe#40312](https://github.com/frappe/frappe/pull/40312)) reads `webserver_host`
and `webserver_port` from `common_site_config.json`, and sends the socket's `X-Frappe-Site-Name`. Hub Core uses both:

- The ops kit's `configurator` sets `webserver_host` = `backend` and `webserver_port` = `8000` on every `up`, unless the file
  has them. The call goes straight to gunicorn, which picks the site from the header. Hub Core pins the framework
  `v16.54.0` (`FRAPPE_BRANCH` in `hub/erpnext/build.sh`) for this; 16.52 and older do not read the keys. The ERP tag
  stays: `v16.50.0` needs the framework `>=16.50.0,<17.0.0`.
- `hub/erpnext/nginx/hub-nginx-entrypoint.sh` changes one line of frappe_docker's `/socket.io` block: `Origin` is
  `$proxy_x_forwarded_proto://$host`. `Host` and `X-Frappe-Site-Name` stay stock.

No site name or host name is written in Hub Core. A company that serves two sites from one frontend sets
`FRAPPE_SITE_NAME_HEADER` to a nginx variable from its `map $host $frappe_site`, and each visitor's socket joins
that visitor's site. A company that builds its own image outside the ops kit needs the same three things: the framework 16.54
or newer, the two keys (`bench set-config -g webserver_host backend` and `bench set-config -gp webserver_port 8000`), and an
`Origin` that matches `Host`.

## The job queue Redis must save to disk

Hub Core keeps the to-do list of its merged jobs (see [Merged jobs](merged-jobs.md)) in the job queue Redis
(`redis_queue` in `common_site_config.json`), not in the cache Redis, which drops old keys. A list that is lost when
Redis restarts is not made again by itself. The ops kit's production file sets `--appendonly yes` on `redis-queue`, with a
volume, `--maxmemory 512mb` and `--maxmemory-policy noeviction`. A company that builds its own compose file needs the
same three things for `redis-queue`.

## Local development

To try a change to this app before there is a release, build from a checkout of Hub Core at
`../hub-core`. The Dockerfile reads its `erp-app` folder as a second build context instead of pulling
the image, and needs no login:

```sh
if [ -n "${HUB_CORE_LOCAL:-}" ]; then
  set -- --build-arg HUB_ERP_SOURCE=local --build-context hub-core=../hub-core/erp-app
else
  set -- --build-arg HUB_CORE_VERSION=<version>
fi
docker build "$@" .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/erp-app }` and `args: { HUB_ERP_SOURCE: local }` in an
override file that only local development uses, because Compose fails on a context path that does
not exist.
