# Secrets: Open WebUI's telemetry and optional parts

More keys of the `open-webui` app: telemetry, the doc router, the Hub terminal and the Microsoft 365 mail
server. The rest are in [open-webui.md](open-webui.md). Labels are in [index.md](index.md).

## Telemetry (over OTLP)

Traces and metrics of the hub program, and traces of Open WebUI, go where the company says.

- `OPENWEBUI_OTEL_ENDPOINT`: Empty turns them off. Grafana Cloud: the OTLP gateway, such as
  `https://otlp-gateway-prod-us-east-3.grafana.net/otlp`. The monitoring app's OTLP receiver, when
  `MONITORING_OTLP_RECEIVER` is true: `http://alloy-otlp:4318`, with the two keys below empty.
- `OPENWEBUI_OTEL_USERNAME`: You fill. Grafana Cloud: the instance id.
- `OPENWEBUI_OTEL_PASSWORD`: You fill. Grafana Cloud: an access token that may write traces and metrics.

## Doc router

Before each turn of an agent with `serves:` in `agents.yaml`, Hub Core's doc router asks a decision model which
docs the message needs, and Open WebUI loads them ([docs/open-webui/doc-router.md](../open-webui/doc-router.md)).
The call goes through LiteLLM in OpenAI's Decisions shape, so any decision model LiteLLM knows will do. With
no key the router is off and the model reads docs itself.

- `OPENWEBUI_DOC_ROUTER_MODEL`: Optional. The LiteLLM model name, `<provider>/<model>`. Empty: `openai/gpt-6-luna`.
- `OPENWEBUI_DOC_ROUTER_API_BASE`: Optional. The provider's address, such as `https://litellm.example.test/v1`
  for a LiteLLM proxy. Empty: the provider's own.
- `OPENWEBUI_DOC_ROUTER_API_KEY`: Optional. The provider's key. Empty: `OPENAI_API_KEY`.

## Hub terminal (admin agent)

Off by default. Open Terminal for the admin agent, which makes Excel files and chart reports with Python. To
turn it on: set `OPENWEBUI_TERMINAL_ENABLED=true`, give the admin agent `terminal: true` in `agents.yaml`, then
run `just open-webui up` and `just open-webui setup`. Only the groups of the agents with `terminal: true` can
use it. Nothing of the company is mounted into it; its only internet access is the Python package index. Read
[terminal-image/README.md](../../terminal-image/README.md).

- `OPENWEBUI_TERMINAL_ENABLED`: true turns it on.
- `OPENWEBUI_TERMINAL_API_KEY`: Generated. The key Open WebUI signs in to the terminal with. The terminal stays
  off without it, and `just open-webui up` says so.
- `OPENWEBUI_TERMINAL_OUTPUT_DAYS`: Optional. Days a finished report in the terminal's `outputs/` folder is
  kept. Empty: 90.
- `OPENWEBUI_TERMINAL_RESET_HOUR`: Optional. The hour (0 to 23, UTC) of the nightly clean of the terminal's
  scratch folder. Empty: 3.
- `OPENWEBUI_TERMINAL_SCRATCH_MB`: Optional. The scratch folder's size, in MB, at which the terminal's `uv`
  refuses new installs until files are deleted. Empty: 2048.
- `OPENWEBUI_TERMINAL_ALLOWED_DOMAINS`: Optional. The sites the terminal may reach, separated by commas. Empty:
  `pypi.org,files.pythonhosted.org`. `any` lifts the filter.
- `OPENWEBUI_TERMINAL_MEMORY`, `OPENWEBUI_TERMINAL_CPUS`: Optional. The terminal's memory (such as `2g`) and
  CPU limits. Empty: `2g` and `2`.

## Microsoft 365 mail server (a mail-drafting agent)

Off by default. Softeria's ms-365-mcp-server in app mode, with three tools unless `OPENWEBUI_MS365_MAIL_TOOLS`
says otherwise: read one folder's messages, read one message, make a reply draft. With those it cannot send,
forward, move, edit or delete mail. "Reply to the sender only" is a prompt rule, not a hard limit: the draft
tool can add To, Cc and Bcc recipients, so check the To and Cc lines of every draft before pressing Send. It
signs in to Microsoft as the company's own app, with a client secret.

To turn it on: make the app in Entra and limit it to the chosen mailbox in Exchange
([ms365-mail-image/README.md](../../ms365-mail-image/README.md), "Turn it on"), fill the three values below,
set `OPENWEBUI_MS365_MAIL_ENABLED=true`, add a `servers:` entry and an agent to `agents.yaml`, then run
`just open-webui up` and `just open-webui setup`.

- `OPENWEBUI_MS365_MAIL_ENABLED`: true turns it on.
- `OPENWEBUI_MS365_MAIL_TENANT_ID`: You fill. The Microsoft 365 tenant id (a GUID). Not `common`.
- `OPENWEBUI_MS365_MAIL_CLIENT_ID`: You fill. The Application (client) id of the company's own app
  registration. The server stops at start without it; it never uses its maker's default app.
- `OPENWEBUI_MS365_MAIL_CLIENT_SECRET`: You fill. A client secret of that app. Entra shows its value once. It
  expires: note the date.
- `OPENWEBUI_MS365_MAIL_API_KEY`: Generated. The key Open WebUI sends to the mail server as `X-Api-Key`.
  `agents.yaml` names it as the header value. The server stays off without it, and `just open-webui up` says so.
- `OPENWEBUI_MS365_MAIL_TOOLS`: Optional. The tools the mail server offers: exact tool names, separated by
  commas, such as
  `list-shared-mailbox-folder-messages,get-shared-mailbox-message,create-shared-mailbox-reply-draft,move-shared-mailbox-message`.
  It replaces the three; a name that is not a plain tool name stops the server at start. Empty: the three
  above. Read "Choose the tools" in the mail image's README before adding one.
