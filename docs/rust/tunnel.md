# The tunnel's rows

The Cloudflare tunnel (the `cloudflared` app) runs on the server only, and its token is in
`secrets/prod.env`. Its public hostnames are set in Cloudflare's dashboard. The Open WebUI app needs these
rows; the service is the app's name on the edge network.

| Row | Public hostname | Service |
|---|---|---|
| Open WebUI | `chat.<domain>` | `http://open-webui:8080` |
| Hub paths | `chat.<domain>/desk/*`, `/phone/*`, `/calls/*` | `http://hub-agents:8800`. The Hub's routes on the chat host; more specific than the Open WebUI row |
| Hub webhooks | `hub.<domain>`, the whole host | `http://hub-agents:8800` |
| Chatwoot sign-in | `<chatwoot host>/desk/*` | `http://hub-agents:8800`, when staff sign in on Chatwoot's host |
| GoTo call stats | `call-stats.<domain>`, the whole host | `http://hub-agents:8800`, only behind its Cloudflare Access app ([goto-call-stats](goto-call-stats/index.md)) |

Every row goes to port 8800, the public port of hub-agents ([program](program.md)). Port 8801 has no
password, so it has no row and must never get one.
