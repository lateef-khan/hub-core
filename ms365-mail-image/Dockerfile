# The Hub mail server: the Microsoft 365 MCP server of Softeria (https://github.com/Softeria/ms-365-mcp-server),
# unchanged and in app mode, with three tools unless the company lists its own (HUB_MS365_MAIL_TOOLS),
# behind supergateway (stdio to Streamable HTTP, which is what Open WebUI speaks). With the three, it lets
# an Open WebUI agent read one mailbox and make reply drafts in it.
# Read README.md. The release workflow pushes it as ghcr.io/lateef-khan/hub-ms365-mail:<version>.
#
# Build (from the repository root):
#   docker build -f ms365-mail-image/Dockerfile -t ghcr.io/lateef-khan/hub-ms365-mail:<version> ms365-mail-image
#
# The base is Softeria's 0.184.0 image, pinned by digest (amd64 and arm64). Raising it is a change
# here and a new release; compare `--list-permissions` and tools/list first (README.md).
FROM ghcr.io/softeria/ms-365-mcp-server:0.184.0@sha256:6a77a5bc1c9b1dbaba96f3b50ddeddc2947afcb715fbc86b25e5503e97f13151

ARG VERSION=dev

# source links the package to this repository, so the release workflow's own token may push it.
LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-ms365-mail" \
      org.opencontainers.image.description="Microsoft 365 MCP server in app mode with three mail tools or a company's own list, behind a Streamable HTTP bridge." \
      org.opencontainers.image.version="${VERSION}"

USER root

# supergateway and everything it needs, as package-lock.json pins them, with no install scripts.
WORKDIR /opt/hub-ms365-mail
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=dev --no-audit --no-fund && npm cache clean --force

# Only root can write these, so nothing in the container changes the default tool list.
COPY tools.txt /etc/hub-ms365-mail/tools.txt
COPY --chmod=755 bin/hub-ms365-mail-entrypoint /usr/local/lib/hub-ms365-mail/hub-ms365-mail-entrypoint

USER node
WORKDIR /home/node
EXPOSE 8000

ENTRYPOINT ["/usr/local/lib/hub-ms365-mail/hub-ms365-mail-entrypoint"]
