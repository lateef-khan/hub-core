import '../just/service.just'

compose := "../hub/secrets/export.sh prod CLOUDFLARE_ .secrets.env && docker compose --project-directory . --file ../hub/cloudflared/compose.yaml" + override + " --env-file .secrets.env"
