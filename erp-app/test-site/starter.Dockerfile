# The starter image: frappe_docker's image (compose.build.yaml passes it in as `frappe`) plus the
# Solufy S3 app, as the company ERPNext image has it (template/*erpnext*/image/Dockerfile). The
# snapshot's site installs none of the extra apps; a branch's apps are added on top by `start`.
FROM frappe

ARG ERPNEXT_S3_COMMIT
RUN mkdir apps/erpnext_s3_integration \
    && curl -fsSL "https://github.com/Solufy-ERPNext-Apps/erpnext_s3_integration/archive/${ERPNEXT_S3_COMMIT}.tar.gz" \
        | tar -xz --strip-components=1 -C apps/erpnext_s3_integration \
    && ./env/bin/pip install --no-cache-dir -e apps/erpnext_s3_integration \
    && ls -1 apps > sites/apps.txt
