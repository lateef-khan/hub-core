ARG HUB_CORE_VERSION=unset

FROM erp AS agents
ARG HUB_ERP_APPS
RUN --network=none env/bin/python -m hub_erp.ai_agents.export /tmp/agno --apps "$HUB_ERP_APPS"

FROM ghcr.io/lateef-khan/hub-agno:${HUB_CORE_VERSION}

COPY --from=agents /tmp/agno/apps/ /srv/agno/apps/
COPY --from=agents /tmp/agno/agents.json /srv/agno/agents.json
COPY --from=agents /tmp/agno/requirements.txt /tmp/agents-requirements.txt

USER root
RUN if [ -s /tmp/agents-requirements.txt ]; then \
        pip install --no-cache-dir --root-user-action=ignore -r /tmp/agents-requirements.txt -c /srv/agno/requirements.txt; \
    fi \
    && rm /tmp/agents-requirements.txt
USER agno

RUN --network=none MODEL_BASE_URL=http://model.invalid/v1 MODEL_API_KEY=build MODEL_ID=build \
    sh -c 'python -m app.import_check && python -m app.check'
