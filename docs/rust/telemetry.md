# Telemetry settings

The program starts its logs, traces and metrics through `hub_settings::telemetry::Telemetry`. Logs
go to the console. Traces and metrics go over OTLP/HTTP and are off unless the endpoint is set. These
are the OpenTelemetry names, shared with Open WebUI:

| Setting | Meaning |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Where to send traces and metrics. Blank or missing turns them off. Hub Core does not choose it: the company's `OPENWEBUI_OTEL_ENDPOINT` sets it, for the program and Open WebUI both. It can be Grafana Cloud's OTLP gateway (`https://otlp-gateway-<zone>.grafana.net/otlp`), the ERP's own Alloy, which puts the traces on the ERP's Traces page and drops the metrics (`http://erp-otlp:4318`, with no sign-in; [template/hub/README.md](../../template/hub/README.md#send-the-apps-traces-to-the-erp)), or any OTLP/HTTP collector |
| `OTEL_BASIC_AUTH_USERNAME`, `OTEL_BASIC_AUTH_PASSWORD` | The sign-in, sent as an `Authorization: Basic` header; for Grafana Cloud the instance id and an access token. Open WebUI reads the same two names. The password is a secret; never logged |
| `OTEL_EXPORTER_OTLP_HEADERS` | Instead of the pair, a ready header such as `Authorization=Basic%20<base64>`; it wins over the pair |
| `OTEL_SERVICE_NAME` | The service name in the traces; `hub-agents` by default (`setup` uses `setup`). A feature's routes and start run in a `feature` span (its `name`) and each job in a `job` span (its `feature` and `name`), so a log line, a trace and a panic say which part wrote them |

Every value is read as the text it was written as: Grafana Cloud's instance id is all digits and is a user
name, not a number. Open WebUI sends only agent data: the compose template turns its metrics off
(`ENABLE_OTEL_METRICS`) and leaves the health check, the socket, the static files and the profile
pictures out of its traces (`OTEL_PYTHON_FASTAPI_EXCLUDED_URLS`).

Each port's HTTP server also records every request as a span and as the metrics
`http_server_requests` and `http_server_request_duration_ms`.
