import '../just/service.just'

compose := "../hub/monitoring/env.sh .secrets.env && docker compose --project-directory . --file ../hub/monitoring/compose.yaml $(../hub/monitoring/profiles.sh)" + override + " --env-file .secrets.env"

prod-down:
    {{compose}} --profile smart down

grafana-load:
    ../hub/monitoring/grafana-load.sh "{{stack_apps}}"
