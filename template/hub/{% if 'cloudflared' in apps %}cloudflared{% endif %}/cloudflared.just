# The Cloudflare tunnel's recipes. cloudflared/justfile imports this file: `just cloudflared <recipe>`.
# The tunnel runs on the server only, so it has only the prod- recipes, and its token is in
# secrets/prod.env. Stopping it cuts the apps off from the internet; they keep running.
#
# The public hostnames are set in Cloudflare's dashboard. The Open WebUI app adds these rows (the
# service is the app's name on the edge network):
#   Open WebUI        chat.<domain>                       http://open-webui:8080
#   phone webhook     <hostname>/webhook                  http://sideband:8792   (OpenAI's incoming call; it checks the signature)
#   GoTo webhook      <hostname>/goto/webhook/*           http://calls:8793      (the path holds a secret)
#   Chatwoot sign-in  <hostname>/desk/open, /desk/callback  http://desk:8794
# Nothing else of the AI programs is public, and glue has no row: Chatwoot's worker sends the agent
# bot's webhook to it over the edge network (OPENWEBUI_GLUE_BOT_URL, http://glue:8787), and the
# tools and the knowledge search are private.

import '../just/service.just'

# Each command first writes the token into .secrets.env.
compose := "../hub/secrets/export.sh prod CLOUDFLARE_ .secrets.env && docker compose --project-directory . --file ../hub/cloudflared/compose.yaml" + override + " --env-file .secrets.env"
