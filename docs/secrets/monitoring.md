# Secrets: server monitoring and the tunnel

The keys of the `monitoring` and `cloudflared` apps. Labels are in [index.md](index.md).

## Server monitoring (Grafana Cloud)

Prod only. Grafana Alloy sends the server's disks, drives, containers and logs to Grafana Cloud over OTLP.
`template/hub/README.md`, "Server monitoring", says how to turn it on.

### Sending

- `MONITORING_OTEL_ENDPOINT`: You fill. Empty: monitoring stays off, and `just monitoring prod-up` names this
  key. Grafana Cloud: the OTLP gateway, such as `https://otlp-gateway-prod-us-east-3.grafana.net/otlp`.
- `MONITORING_OTEL_USERNAME`: You fill. Grafana Cloud: the instance id.
- `MONITORING_OTEL_PASSWORD`: You fill. Grafana Cloud: an access token that may write metrics and logs
  (`metrics:write`, `logs:write`).
- `MONITORING_SMART`: Optional. false turns off the SMART exporter, the drive health reader, such as on a
  virtual server whose disks have no SMART data. Empty: on.
- `MONITORING_OTLP_RECEIVER`: Optional. true turns on the apps' OTLP receiver: the apps' containers may then
  send their traces and metrics to `http://alloy-otlp:4318`, which sends them on with the keys above. An app
  sends there only when its own endpoint says so (`OPENWEBUI_OTEL_ENDPOINT`, `AGNO_OTEL_ENDPOINT`). Empty: off.
  The token must then also be allowed to write traces (`traces:write`).

### Dashboard and alerts

Read only by `just monitoring grafana-load`, which loads the dashboard and the alert rules. The alerts go to
the emails, the Google Chat space, or both.

- `MONITORING_GRAFANA_URL`: You fill. The Grafana Cloud stack's address, such as `https://<stack>.grafana.net`.
- `MONITORING_GRAFANA_TOKEN`: You fill. A Grafana service account token (Administration > Users and access >
  Service accounts), role Editor: it writes the folder, the dashboard, the alert rules and the contact point.
  Not the OTLP token above, which Grafana's API does not take.
- `MONITORING_ALERT_EMAILS`: Optional. Email addresses, separated by `;`. Grafana Cloud sends the emails itself.
- `MONITORING_ALERT_GOOGLE_CHAT_URL`: Optional. A Google Chat space's incoming webhook (Apps & integrations >
  Webhooks). The URL holds the space's key: anyone with it can post there.

## Cloudflare Tunnel

- `CLOUDFLARE_TUNNEL_TOKEN`: You fill. Prod only. Zero Trust > Networks > Tunnels > your tunnel > the install
  command: the long string after `--token`. Anyone with it can serve traffic for your hostnames.
