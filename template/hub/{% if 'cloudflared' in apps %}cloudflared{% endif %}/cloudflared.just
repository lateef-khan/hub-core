# The Cloudflare tunnel's recipes. cloudflared/justfile imports this file: `just cloudflared <recipe>`.
# The tunnel runs on the server only, so it has only the prod- recipes, and its token is in
# secrets/prod.env. Stopping it cuts the apps off from the internet; they keep running.
#
# The public hostnames are set in Cloudflare's dashboard. The Open WebUI app adds these rows (the
# service is the app's name on the edge network):
#   Open WebUI        chat.<domain>                       http://open-webui:8080
#   Hub paths         chat.<domain>/desk/*, /phone/*, /calls/*   http://hub-agents:8800  (the Hub's routes on the chat host; more specific than the Open WebUI row)
#   Hub webhooks      hub.<domain> (the whole host)       http://hub-agents:8800
#   Chatwoot sign-in  <chatwoot host>/desk/*              http://hub-agents:8800  (when staff sign in on Chatwoot's host)
#   GoTo call stats   <own host>/goto-call-stats/*        http://hub-agents:8800  (optional; hub.<domain> reaches it too. The host goes in OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS)
# Port 8800 of hub-agents is the public one: OpenAI's incoming-call webhook (/phone/webhook, it
# checks the signature), GoTo's webhook (/calls/goto/webhook/<secret>, the path holds the secret) and
# the staff sign-in (/desk/open, /desk/callback), the sign-out page (/desk/sign-out-chat) and the
# GoTo call stats tools (/goto-call-stats/mcp, a bearer token, OPENWEBUI_GOTO_CALL_STATS_TOKEN). The
# routes with no password are on port 8801, which has no row and must never get one: the agent bot's
# webhook (OPENWEBUI_CHAT_BOT_URL,
# http://hub-agents:8801/chat, sent by Chatwoot's worker over the edge network), the model's tools and
# the knowledge search.

import '../just/service.just'

# Each command first writes the token into .secrets.env.
compose := "../hub/secrets/export.sh prod CLOUDFLARE_ .secrets.env && docker compose --project-directory . --file ../hub/cloudflared/compose.yaml" + override + " --env-file .secrets.env"
