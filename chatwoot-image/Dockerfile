# The Hub Core files for a company's Chatwoot image, as a files-only image: no Chatwoot, no
# operating system, nothing to run. A company's Dockerfile copies the files out of it with
# COPY --from. See README.md. The release workflow pushes it as ghcr.io/lateef-khan/hub-chatwoot:<version>.
#
# Build (from the repository root):
#   docker build -f chatwoot-image/Dockerfile -t ghcr.io/lateef-khan/hub-chatwoot:<version> chatwoot-image
FROM scratch

ARG VERSION=dev

# source links the package to this repository, so the release workflow's own token may push it.
LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-chatwoot" \
      org.opencontainers.image.description="Files only, not runnable: the Hub Core files for a Chatwoot image (bin/brand-icons and initializers/). Copy them with COPY --from." \
      org.opencontainers.image.version="${VERSION}"

COPY bin /bin
COPY initializers /initializers
