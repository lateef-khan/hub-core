# The source of the framework app hub_erp, as a files-only image: no framework, no operating system, nothing to
# run. A company's ERP Dockerfile copies the app out of it with COPY --from. See
# hub_erp/README.md. The release workflow pushes it as ghcr.io/lateef-khan/hub-erp:<version>.
#
# Build (from the repository root):
#   docker build -f erp-app/Dockerfile -t ghcr.io/lateef-khan/hub-erp:<version> erp-app
FROM scratch

ARG VERSION=dev

# source links the package to this repository, so the release workflow's own token may push it.
LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-erp" \
      org.opencontainers.image.description="Files only, not runnable: the hub_erp framework app (/hub_erp). Copy it into a framework bench's apps/ with COPY --from." \
      org.opencontainers.image.version="${VERSION}"

COPY hub_erp /hub_erp
