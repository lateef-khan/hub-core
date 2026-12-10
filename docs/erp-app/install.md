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

# The S3 app at its pinned commit, the source only: the recipe below installs it.
ARG ERPNEXT_S3_COMMIT=<commit>
RUN mkdir apps/erpnext_s3_integration \
    && curl -fsSL "https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration/archive/${ERPNEXT_S3_COMMIT}.tar.gz" \
        | tar -xz --strip-components=1 -C apps/erpnext_s3_integration

COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
# The company app, which names hub_erp in required_apps.
COPY --chown=frappe:root acme_custom apps/acme_custom
# Hub Core's recipe installs every app with the packages of its own pyproject.toml. The framework image's packages
# keep their versions, except the ones on Hub Core's override list (docs/erp-app/python-packages.md).
RUN --mount=type=bind,from=hub-erpnext,target=/opt/hub-erpnext \
    ./env/bin/python /opt/hub-erpnext/install_apps.py apps/erpnext_s3_integration apps/hub_erp apps/acme_custom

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

`hub-erpnext` is the ops kit's `hub/erpnext/` folder, a second build context that `hub/erpnext/build.sh` passes.
Build it with the version:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> --build-context hub-erpnext=../hub/erpnext .
```

Then install the company app on the site. It brings `hub_erp` with it:

```sh
bench --site <site> install-app acme_custom
```

To take a newer Hub Core release, change `HUB_CORE_VERSION`, rebuild, and run `bench --site <site>
migrate`.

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
docker build --build-context hub-erpnext=../hub/erpnext "$@" .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/erp-app }` and `args: { HUB_ERP_SOURCE: local }` in an
override file that only local development uses, because Compose fails on a context path that does
not exist.

## What the image needs around it

- [PDFs and Chromium](pdfs-and-chromium.md): the browser the framework makes PDFs with, and the `chromium_path` Hub Core sets
- [Live updates and the framework 16.54](live-updates.md): the realtime server, the `Origin` header and the two
  `webserver_*` keys
- [The job queue Redis must save to disk](job-queue-redis.md): what the merged jobs need from `redis-queue`
