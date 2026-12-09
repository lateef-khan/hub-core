ARG HUB_CORE_VERSION=unset
ARG HUB_ERP_SOURCE=registry

FROM ghcr.io/lateef-khan/hub-erp:${HUB_CORE_VERSION} AS hub-erp-registry

FROM scratch AS hub-erp-local
COPY --from=hub-core hub_erp /hub_erp

FROM hub-erp-${HUB_ERP_SOURCE} AS hub-erp

FROM frappe

USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
USER frappe

RUN chromium-headless-shell --version

ARG ERPNEXT_S3_COMMIT=771987448064412332c809cc7ce2a2782a752987
RUN mkdir apps/erpnext_s3_integration \
    && curl -fsSL "https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration/archive/${ERPNEXT_S3_COMMIT}.tar.gz" \
        | tar -xz --strip-components=1 -C apps/erpnext_s3_integration \
    && ./env/bin/pip install --no-cache-dir -e apps/erpnext_s3_integration

COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
RUN ./env/bin/pip list --format=freeze --exclude-editable > /tmp/installed.txt \
    && ./env/bin/pip install --no-cache-dir -c /tmp/installed.txt -e apps/hub_erp \
    && rm /tmp/installed.txt

RUN ls -1 apps > sites/apps.txt \
    && ln -s /home/frappe/frappe-bench/assets sites/assets \
    && (cd apps/hub_erp && npm ci --omit=dev --ignore-scripts --no-audit --no-fund) \
    && ESBUILD_TARGET=es2020 bench build --app hub_erp \
    && rm sites/assets

COPY --from=hub-erpnext nginx/security_headers.conf /templates/nginx/
COPY --from=hub-erpnext --chmod=755 nginx/hub-nginx-entrypoint.sh /usr/local/bin/
