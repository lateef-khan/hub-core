# One test site's image: the starter image plus the app folders `start` was given (copied into
# apps/ of the build context). Installs each like the company ERPNext Dockerfile does: pip install
# with no dependencies (Frappe's environment already has them), the app's npm packages if it has
# any, and Frappe's asset build for an app that has a public folder.
ARG STARTER
FROM ${STARTER}

ARG APPS=""
COPY --chown=frappe:root apps/ apps/
RUN set -e; \
    for a in $APPS; do \
        ./env/bin/pip install --no-cache-dir --no-deps -e "apps/$a"; \
        if [ -f "apps/$a/package-lock.json" ]; then (cd "apps/$a" && npm ci --ignore-scripts --no-audit --no-fund); \
        elif [ -f "apps/$a/package.json" ]; then (cd "apps/$a" && npm install --ignore-scripts --no-audit --no-fund); fi; \
    done; \
    ls -1 apps > sites/apps.txt; \
    ln -s /home/frappe/frappe-bench/assets sites/assets; \
    for a in $APPS; do \
        if [ -d "apps/$a/$a/public" ]; then bench build --app "$a"; fi; \
    done; \
    rm sites/assets
