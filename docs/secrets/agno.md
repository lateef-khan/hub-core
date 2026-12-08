# Secrets: Agno

The keys of the `agno` app. Labels are in [index.md](index.md). `just agno` strips the `AGNO_` prefix:
`AGNO_<NAME>` reaches the company's agents (`agno/agents/`) as `<NAME>`. `template/hub/README.md`, "Agno", says
what it is and how to write an agent; [agno-image/README.md](../../agno-image/README.md) lists the settings
the image reads.

- `AGNO_JWT_VERIFICATION_KEY`: Set by `just erpnext setup`. The ERP site's public key: every caller signs in
  to Agno with a run note the site signed, and Agno checks it with this key. It is no secret. Agno does not
  start without it: `just agno up` and `prod-up` name this key.
- `AGNO_DATABASE_URL`: Generated in prod. Agno's role, password and database on the shared server in
  `postgres/`. Dev: empty for `postgres://agno:agno@postgres:5432/agno`.
- `AGNO_ERP_MCP_URL`: Optional. The ERP's MCP endpoint that `erp_tools()` reaches. Empty:
  `http://erpnext:8080/api/v2/mcp`, the stack's own ERP.
- `AGNO_MAIL_MCP_URL`: Optional. The Outlook mail server's MCP endpoint that `outlook_mail_tools()` and
  `Mailbox` reach. Empty: `http://ms365-mail:8000/mcp`, the stack's own mail server.
- `AGNO_MS365_MAIL_API_KEY`: You fill, when an agent or a workflow step uses the Outlook mail server. Copy
  the value of `OPENWEBUI_MS365_MAIL_API_KEY`: the mail server takes that one key. Empty: a mail call fails and
  names the key.
- `AGNO_MODEL_BASE_URL`, `AGNO_MODEL_API_KEY`, `AGNO_MODEL_ID`: The company's model, for `company_model()` in
  `agno/agents/`: an OpenAI-compatible server's base URL, its key, and the model's name there. An agent file
  that calls `company_model()` stops without them.
- `AGNO_OTEL_ENDPOINT`: Optional. Where its traces go over OTLP/HTTP, like `OPENWEBUI_OTEL_ENDPOINT`; set the
  same values to send both apps to one place. Empty: no traces. The monitoring app's OTLP receiver, when
  `MONITORING_OTLP_RECEIVER` is true: `http://alloy-otlp:4318`, with the two keys below empty.
- `AGNO_OTEL_USERNAME`: Grafana Cloud: the instance id.
- `AGNO_OTEL_PASSWORD`: Grafana Cloud: an access token that may write traces.
