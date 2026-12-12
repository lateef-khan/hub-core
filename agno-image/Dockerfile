FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.13-slim

ARG VERSION=dev

LABEL org.opencontainers.image.source="https://github.com/lateef-khan/hub-core" \
      org.opencontainers.image.title="hub-agno" \
      org.opencontainers.image.description="Agno's AgentOS with the company's agents, telemetry off and a required key, for the Hub." \
      org.opencontainers.image.version="${VERSION}"

COPY requirements.txt /srv/agno/requirements.txt
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv pip install --system --compile-bytecode --no-cache -r /srv/agno/requirements.txt

ENV AGNO_TELEMETRY=false \
    PYTHONPATH=/srv/agno \
    PYTHONUNBUFFERED=1

RUN useradd --system --create-home --uid 10001 agno
WORKDIR /srv/agno
COPY app/ app/
COPY hub_agno/ hub_agno/
COPY --chmod=755 scripts/hub-agno-agents /usr/local/bin/hub-agno-agents
USER agno

EXPOSE 7777
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7777"]
