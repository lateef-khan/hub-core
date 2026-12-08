# The Hub's AgentOS: Agno's server (https://docs.agno.com/) with the company's agents, its data in Postgres. Read
# README.md. The release workflow pushes it as ghcr.io/lateef-khan/hub-agno:<version>.
#
# Build (from the repository root):
#   docker build -f agno-image/Dockerfile -t ghcr.io/lateef-khan/hub-agno:<version> agno-image
FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.13-slim

ARG VERSION=dev

# source links the package to this repository, so the release workflow's own token may push it.
LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-agno" \
      org.opencontainers.image.description="Agno's AgentOS with the company's agents, telemetry off and a required key, for the Hub." \
      org.opencontainers.image.version="${VERSION}"

COPY requirements.txt /tmp/requirements.txt
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv pip install --system --compile-bytecode --no-cache -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

# The app passes telemetry=False too: Agno sends telemetry unless both are off (https://docs.agno.com/telemetry.md).
# PYTHONPATH: the company's agent files and tests import hub_agno from any command.
ENV AGNO_TELEMETRY=false \
    PYTHONPATH=/srv/agno \
    PYTHONUNBUFFERED=1

RUN useradd --system --create-home --uid 10001 agno
WORKDIR /srv/agno
COPY app/ app/
COPY hub_agno/ hub_agno/
# The company's agno/agents/ is mounted read-only at /srv/agno/agents. Without it the AgentOS has no agent.
USER agno

EXPOSE 7777
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7777"]
