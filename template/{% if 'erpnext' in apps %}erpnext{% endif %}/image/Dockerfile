# The company's ERP image: frappe_docker's image (the framework and the apps in ../apps.json), plus the
# Solufy S3 app, Hub Core's hub_erp app, the company's own framework app, and the frame header. Hub
# Core's build script (hub/erpnext/build.sh) passes in `frappe` (the base image it builds first),
# HUB_CORE_VERSION (_commit in ../../.copier-answers.yml), and the `hub-erpnext` context
# (hub/erpnext/).
#
# Hub Core ships its hub_erp app as a files-only image, ghcr.io/lateef-khan/hub-erp:<version>. It is
# not a base image: the image below still starts from the frappe_docker build. Pulling it needs a
# login, which the recipes do (hub/registry/with-registry.sh).

ARG HUB_CORE_VERSION=unset
# registry (default) or local: HUB_CORE_LOCAL=1 reads ../../hub-core/erp-app instead, with no login.
ARG HUB_ERP_SOURCE=registry

# Both sources give the same files: /hub_erp.
FROM ghcr.io/lateef-khan/hub-erp:${HUB_CORE_VERSION} AS hub-erp-registry

FROM scratch AS hub-erp-local
COPY --from=hub-core hub_erp /hub_erp

FROM hub-erp-${HUB_ERP_SOURCE} AS hub-erp

FROM frappe

# tesseract (Apache-2.0) reads the callout numbers when hub_erp's Exploded View imports a drawing PDF. It is a program,
# not a Python package: the PDF library (pypdfium2) comes with the ERP. Without tesseract the import still places every
# callout box, and a person types the numbers. The base image runs as frappe, so root is only for this step.
USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
USER frappe

# The framework makes Chrome PDFs with the image's Chromium (frappe_docker's INSTALL_CHROMIUM, on by default). The
# compose configurator points chromium_path at it (Hub Core's docs/erp-app/install.md, "PDFs and Chromium"). If a build
# argument took it out, or it cannot start, a PDF would come out with no pages, so stop the build here.
RUN chromium-headless-shell --version

# The Solufy S3 app, at one commit. It has no release tags, and `bench get-app` (what apps.json drives)
# takes a branch or a tag but not a commit, so it is fetched here instead. Hub Core's hub_erp patches
# this app (its README, "S3"), so move to a new commit only after reading what changed against those fixes.
ARG ERPNEXT_S3_COMMIT=66f50ca3376dc8f26faad7392f9f67ddf82cce46
RUN mkdir apps/erpnext_s3_integration \
    && curl -fsSL "https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration/archive/${ERPNEXT_S3_COMMIT}.tar.gz" \
        | tar -xz --strip-components=1 -C apps/erpnext_s3_integration \
    && ./env/bin/pip install --no-cache-dir -e apps/erpnext_s3_integration

# Hub Core's ERP side of the front door and the site setup. `just erpnext setup` and the migrate
# service install it on the site.
COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/hub_erp
# hub_erp's Python packages that the framework lacks: Avalara's SDK, for the tax service's Avalara provider, pybreaker, the
# circuit breaker of the address services, and DuckDB, for the nightly job-events ship (hub_erp/job_events/parquet.py).
# The same versions as hub_erp's pyproject.toml.
RUN ./env/bin/pip install --no-cache-dir "Avalara==26.10.1" "pybreaker==1.4.1" "duckdb==2.0.1"

# The company's own app, which names hub_erp in required_apps and sets its hub_erp_* hooks (hub_erp's
# README, "The company app's hooks"). Add it to site_apps in ../justfile, and to `bench build` below.
# COPY --chown=frappe:root acme_custom apps/acme_custom
# RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/acme_custom

# frappe_docker's build ran before these apps were here, so list every app again and run the framework's
# asset build for each new one. The assets live in /home/frappe/frappe-bench/assets, and the
# entrypoint links sites/assets to them on every start, so link it the same way for the build.
#
# hub_erp's Desk bundles import TanStack packages (hub_erp's package.json), and the framework installs an app's packages
# only when the app has a build script, so install them here, from the lockfile. The TanStack Query build uses
# `for await`, which the framework's default es2017 target cannot compile, so build hub_erp for es2020.
RUN ls -1 apps > sites/apps.txt \
    && ln -s /home/frappe/frappe-bench/assets sites/assets \
    && (cd apps/hub_erp && npm ci --omit=dev --ignore-scripts --no-audit --no-fund) \
    && ESBUILD_TARGET=es2020 bench build --app hub_erp \
    && rm sites/assets

# The ERP is the front door and frames the other apps, and nothing frames the ERP, so the frontend
# writes Hub Core's security headers on start instead of the stock X-Frame-Options SAMEORIGIN.
COPY --from=hub-erpnext nginx/security_headers.conf /templates/nginx/
COPY --from=hub-erpnext --chmod=755 nginx/hub-nginx-entrypoint.sh /usr/local/bin/
