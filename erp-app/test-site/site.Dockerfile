# One test site's image: the starter image plus the app folders `start` was given (copied into
# apps/ of the build context). Installs each like the company ERP Dockerfile does, the app's npm
# packages if it has any (not its test tools), and the framework's asset build for an app that has a public
# folder. The pip install brings the app's own Python packages: an app such as payments needs stripe,
# braintree and more, which the framework's environment lacks, and without them install-app stops half-way.
# (The company image gets them from apps.json; a folder given to `start` has no other way.) The build
# targets es2020, as the company image does: hub_erp's bundles import TanStack Query, which es2017 can not compile.
# `bench build` also runs an app's own `build` script: hub_erp's builds its frappe-ui pages (frontend/), which needs yarn and network.
ARG STARTER
FROM ${STARTER}

# tesseract reads the callout numbers when hub_erp's Exploded View imports a drawing PDF, as it does in the company
# image (template/*erpnext*/image/Dockerfile). It is installed here and not in starter.Dockerfile, so adding it does
# not change the snapshot's name: no 70 minute rebuild.
USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
USER frappe

# The framework makes Chrome PDFs with the image's Chromium, which the configurator in compose.yaml sets as chromium_path, as the
# company image does. Stop the build if it cannot start. Here and not in starter.Dockerfile, for the same reason as tesseract.
RUN chromium-headless-shell --version

# The company image's frontend start (test-site.sh copies the ops kit's nginx folder into the build folder): the
# security headers, and the realtime Origin that matches the visitor's Host, so a comment shows live on a test site too.
COPY nginx/security_headers.conf /templates/nginx/
COPY --chmod=755 nginx/hub-nginx-entrypoint.sh /usr/local/bin/

ARG APPS=""
COPY --chown=frappe:root apps/ apps/
RUN set -e; \
    for a in $APPS; do \
        ./env/bin/pip install --no-cache-dir -e "apps/$a"; \
        if [ -f "apps/$a/package-lock.json" ]; then \
            (cd "apps/$a" && npm ci --omit=dev --ignore-scripts --no-audit --no-fund); \
        elif [ -f "apps/$a/package.json" ]; then \
            (cd "apps/$a" && npm install --omit=dev --ignore-scripts --no-audit --no-fund); \
        fi; \
    done; \
    ls -1 apps > sites/apps.txt; \
    ln -s /home/frappe/frappe-bench/assets sites/assets; \
    for a in $APPS; do \
        if [ -d "apps/$a/$a/public" ]; then ESBUILD_TARGET=es2020 bench build --app "$a"; fi; \
    done; \
    rm sites/assets
