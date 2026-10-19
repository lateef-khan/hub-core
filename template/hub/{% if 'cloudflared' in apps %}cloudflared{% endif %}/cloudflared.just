# The Cloudflare tunnel's recipes. cloudflared/justfile imports this file: `just cloudflared <recipe>`.
# The tunnel runs on the server only, so it has only the prod- recipes, and its token is in
# secrets/prod.env. Stopping it cuts the apps off from the internet; they keep running.

import '../just/service.just'

# Each command first writes the token into .secrets.env.
compose := "../hub/secrets/export.sh prod CLOUDFLARE_ .secrets.env && docker compose --project-directory . --file ../hub/cloudflared/compose.yaml" + override + " --env-file .secrets.env"
