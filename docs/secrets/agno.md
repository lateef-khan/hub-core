# Secrets: Agno

The keys of Agno, the `agno` service of the ERP app. Labels are in [index.md](index.md). `just erpnext` strips the
`AGNO_` prefix: `AGNO_<NAME>` reaches the company's agents as `<NAME>`. `template/hub/README.md`, "Agno", says
what it is and how to write an agent; [agno-image/README.md](../../agno-image/README.md) lists the settings
the image reads.

- `AGNO_JWT_VERIFICATION_KEY`: Set by `just erpnext setup`. The ERP site's public key: every caller signs in
  to Agno with a run note the site signed, and Agno checks it with this key. It is no secret. Agno does not
  start without it: `just erpnext up`, `prod-up` and `prod-update` name this key.
- `AGNO_PROGRAM_JWT_VERIFICATION_KEY`: Optional. The public half of `OPENWEBUI_HUB_AGNO_KEY`, one OpenSSH line:
  Agno and the ERP check the chat's and the phone's run notes with it
  ([docs/rust/agno-switch.md](../rust/agno-switch.md)). It is no secret. Empty: only the ERP signs in to Agno.
- `AGNO_DATABASE_URL`: Generated in prod. Agno's role, password and database on the shared server in
  `postgres/`. Dev: empty for `postgres://agno:agno@postgres:5432/agno`.
- `AGNO_ERP_MCP_URL`: Optional. The ERP's MCP endpoint that `erp_tools()` reaches. Empty:
  `http://erpnext:8080/api/v2/mcp`, the stack's own ERP.
- `AGNO_MAIL_MCP_URL`: Optional. The Outlook mail server's MCP endpoint that `outlook_mail_tools()` and
  `Mailbox` reach. Empty: `http://ms365-mail:8000/mcp`, the stack's own mail server.
- `AGNO_MS365_MAIL_API_KEY`: You fill, when an agent or a workflow step uses the Outlook mail server. Copy
  the value of `OPENWEBUI_MS365_MAIL_API_KEY`: the mail server takes that one key. Empty: a mail call fails and
  names the key.
- `AGNO_ERP_SIGNING_KEY`: Set by `just erpnext setup`. Agno's own key: it signs each read of the model servers
  from the ERP's AI Settings, the only home of the model keys ([AI settings](../erp-app/ai-settings.md)). The ERP
  derives it from the site's encryption key. Empty: an agent that calls `company_model()` fails with "No model
  server".
- `AGNO_ERP_URL`: Optional. The ERP's base address for that read. Empty: `http://erpnext:8080`, the stack's own ERP.
- `AGNO_OTEL_ENDPOINT`: Optional. Where its traces go over OTLP/HTTP, like `OPENWEBUI_OTEL_ENDPOINT`; set the
  same values to send both apps to one place. Empty: no traces. The ERP's Traces page, when
  `ERPNEXT_OTEL_RECEIVER` is true: `http://erp-otlp:4318`, with the two keys below empty.
- `AGNO_OTEL_USERNAME`: Grafana Cloud: the instance id.
- `AGNO_OTEL_PASSWORD`: Grafana Cloud: an access token that may write traces.
