# Reach GoTo call stats from Claude

The same shape as a custom connector anywhere: the endpoint is `/goto-call-stats/mcp` on the public port,
8800, on a host of its own that the tunnel publishes behind Cloudflare Access with Managed OAuth. Only the
people Access lets in can use it. The reports name staff, so let in only the people who may see them.

## Cloudflare (dashboard, in this order)

1. **Zero Trust, Access, Applications, Add an application, Self-hosted.**
   - Domain: the feature's host, such as `call-stats.<domain>`.
   - Policy: Allow, only the people who may see call reports.
   - Advanced settings: **Managed OAuth** on, and dynamic client registration on.
   - Allowed redirect URIs: `https://claude.ai/api/mcp/auth_callback` and
     `https://claude.com/api/mcp/auth_callback`.
   - Session duration: 1 to 2 weeks. Access token lifetime: the default, 15 minutes.
2. **Networks, Tunnels, the tunnel, Public Hostname.** Add `call-stats.<domain>` to
   `http://hub-agents:8800` ([tunnel](../tunnel.md)). Put the same host in
   `OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS`, then `just open-webui prod-up`.
3. **Probe from outside**, with no login:

   ```bash
   curl -si https://call-stats.<domain>/goto-call-stats/mcp -H 'Content-Type: application/json' \
       -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}' \
       | grep -i -E '^HTTP|^www-authenticate'
   ```

   It must give `401` and a `www-authenticate` header. A `200` means Access is not in front: delete the
   tunnel row at once.

Make the Access app before the tunnel row. Never put `hub.<domain>` in the allowed hosts: that host has no
Access app, and the tools would answer anyone on it.

## Claude (each person)

claude.ai, **Settings, Connectors, Add custom connector**, the address
`https://call-stats.<domain>/goto-call-stats/mcp`, **Connect**, then log in through Cloudflare Access. The
connector then works in claude.ai, Claude Desktop and the mobile app.

## Known gap

The program does not check Cloudflare's `Cf-Access-Jwt-Assertion`. From outside the only way in is the
tunnel, but a container on the edge network can call port 8800 with the feature's host name and no login.
