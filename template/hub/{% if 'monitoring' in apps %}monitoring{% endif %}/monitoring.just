# The server monitoring's recipes. monitoring/justfile imports this file: `just monitoring <recipe>`.
# It runs on the server only, so it has only the prod- recipes. Its keys are in secrets/prod.env:
# the Grafana Cloud OTLP sign-in (MONITORING_OTEL_*), and for
# `grafana-load` the Grafana API token and where the alerts go. hub/README.md, "Server monitoring",
# says how to turn it on.

import '../just/service.just'

# Each command first writes the sign-in into .secrets.env (hub/monitoring/env.sh). The SMART exporter
# is part of every command unless MONITORING_SMART is false, and the apps' OTLP receiver only when
# MONITORING_OTLP_RECEIVER is true.
compose := "../hub/monitoring/env.sh .secrets.env && docker compose --project-directory . --file ../hub/monitoring/compose.yaml $(../hub/monitoring/profiles.sh)" + override + " --env-file .secrets.env"

# Production: stop every agent, also the SMART exporter after MONITORING_SMART was set to false and
# the OTLP receiver after MONITORING_OTLP_RECEIVER was.
prod-down:
    {{compose}} --profile smart --profile otlp down

# Safe to run again: each run replaces what the last one loaded for this stack. Runs from the laptop
# or the server; it needs curl and jq, and only reads secrets/prod.env.
# Load the dashboard, the alert rules and the alert contact points into Grafana Cloud.
grafana-load:
    ../hub/monitoring/grafana-load.sh "{{stack_apps}}"
