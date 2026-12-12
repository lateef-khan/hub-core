ARG HUB_CORE_VERSION=unset

FROM ghcr.io/lateef-khan/hub-agno:${HUB_CORE_VERSION} AS hub-agno

FROM erp AS agents
ARG HUB_ERP_APPS
RUN --network=none --mount=type=bind,from=hub-agno,source=/usr/local/bin/hub-agno-agents,target=/usr/local/bin/hub-agno-agents \
    hub-agno-agents export /tmp/agno "$HUB_ERP_APPS"

FROM hub-agno

USER root
RUN --mount=type=bind,from=agents,source=/tmp/agno,target=/tmp/agno \
    hub-agno-agents install /tmp/agno
USER agno

RUN --network=none hub-agno-agents check
