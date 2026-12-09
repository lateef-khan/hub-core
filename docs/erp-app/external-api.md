# External API clients

`external_api/` holds Python clients for services that Hub Core runs beside the ERP. A company app's code
(a scheduled job, a hook) imports them, so each company does not write its own. They read no settings: the
caller passes the URL, the key or token, the model and the timeouts.

| Client | Service |
| --- | --- |
| `ms365_mail.client.Ms365MailClient` | Hub Core's mail server ([ms365-mail-image/README.md](../../ms365-mail-image/README.md)), over MCP |
| `open_webui.agent.OpenWebUiAgent` | One Open WebUI agent: one question, its final answer |
| `agno.client.AgnoAgent`, `agno.client.AgnoWorkflow` | One agent or workflow of the stack's Agno, by its id: [The ERP's Agno client](../agno/erp-client.md) |

## Errors

Each client raises its own error: `Ms365MailError`, `OpenWebUiError` or `AgnoError`. Each comes from
`ExternalApiError` (`external_api/types/external_api_error.py`), so a caller that uses more than one can catch the one. An error means
the service said no, gave an answer of another shape, or did not answer in time. Its text is for a log and
never holds the key or the token.

## Mail server

```python
with Ms365MailClient("http://ms365-mail:8000/mcp", key, "service@example.com") as mail:
    found = mail.call("list-shared-mailbox-folder-messages", {"mailFolderId": "inbox", "top": 10}, Messages)
```

- The key is `OPENWEBUI_MS365_MAIL_API_KEY` of `secrets/<env>.env`. The client sends it as `X-Api-Key`.
- `with` opens one MCP session and closes it at the end. Each open session is a server process of about
  100 MB, so use one session for a run, not one for each call.
- `call(tool, arguments, shape)` adds the mailbox as `userId`. `shape` is the caller's pydantic model of the
  tool's JSON answer (Microsoft Graph's fields; let it ignore unknown fields). An answer of another shape is an
  error.
- The tools are the ones the server offers: three by default, more with `OPENWEBUI_MS365_MAIL_TOOLS`. See
  [Choose the tools](../../ms365-mail-image/README.md#choose-the-tools).
- The server is on the `mail` network with Open WebUI only. A company that calls it from the ERP must put
  the server and the ERP worker on one network in its own compose files.

## Open WebUI agent

TO BE DELETED when Open WebUI goes away: the switch to Agno is on each AI Agent record
([The ERP runs an agent by name](../agno/erp-jobs.md)).
The reply is `AgentReply` (`external_api/types/agent_reply.py`), shared with the Agno client.

```python
with OpenWebUiAgent("http://open-webui:8080", token, "helper") as agent:
    reply = agent.ask("Where is order 1001?")  # reply.text, reply.tools, reply.seconds
```

- The token is a service account's API key, `OPENWEBUI_<ACCOUNT>_TOKEN`, which setup writes for each name
  in `service_accounts` of `open-webui/agents.yaml` ([docs/rust/setup/index.md](../rust/setup/index.md)). The account
  must be allowed to use the agent's model.
- Open WebUI (v0.13.3) runs an agent's tools itself only for a saved chat, a streamed request and the tool
  ids that the request names. So `ask` reads the agent's tool ids once from its model record, makes a chat,
  asks on it streamed with those ids and no `session_id`, reads the saved answer, and always deletes the
  chat. A `session_id` would also give the model Open WebUI's own built-in tools.
- The answer is the model's last message, never a tool's result. An error or an empty answer is an error.
- `ask(question, response_format=...)` sends a `response_format` (such as a JSON schema) to the model as
  given. Not every model obeys it together with tools, so check the answer's shape in code too.
- `answer_seconds` (240 by default) limits the answer; `call_seconds` (30) limits each other call. A
  timeout does not stop Open WebUI's answer, and there is no task to stop. Give the agent only tools whose
  late run is safe, such as lookups.
