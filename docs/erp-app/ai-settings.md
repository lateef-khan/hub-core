# AI settings: the model servers

The models that the company's Agno agents ask. **AI Settings** is a page of the ERP, in the Integrations sidebar right
after Tracking (`AI`). Only System Manager reads and changes it. It is the only home of the model keys: no env file,
image or agent file holds one.

Open WebUI keeps its own model settings. Nothing here changes Open WebUI.

## The page

One table, **Model Servers**, in the order Agno tries them:

| Field | What it is |
| --- | --- |
| Address | The base address of an OpenAI-compatible server, such as `https://api.openai.com/v1` or a local `http://ollama:11434/v1` |
| API Key | The server's key. A Password field: stored encrypted and never sent to a browser. Empty for a server that takes no key |
| Model | The model's name at that server, such as `gpt-5` |

A save stops, and names the row, when an address does not start with `https://` or `http://`, or a row has no model.
An empty table is allowed; then a run of an agent that uses `company_model()` fails with "No model server" and says
where to add one.

The code is `hub_erp/ai_settings/` and the DocTypes `hub_erp/hub_erp/doctype/ai_settings/` and `ai_model_server/`.

## The order, and when Agno goes to the next server

Each model call of an agent asks the first server. Agno's own fallback (`agno/models/fallback.py` of the pinned
Agno) moves to the next server, in the table's order, when the call:

- gets no answer (the server is down or does not resolve), after the OpenAI client's own retries;
- gets a 5xx or a 429 (too many requests).

A server that refuses the request itself (400, 401, 403, 404, 413, 422, such as a wrong key or a model it does not
have) is not skipped: the run fails with that error, because it is a setting to fix here, not an outage. When every
server fails, the run fails with the first server's error.

## Effort

Each AI Agent record of an Agno agent has **Effort**: Low, Medium or High ([AI agents](ai-agents.md#the-ai-agent-record)).
It is the `reasoning_effort` that each call of that agent sends to every server: how hard the model thinks before it
answers. Higher is slower and costs more. Empty: the field is not sent, and each server uses its own default. A model
that does not think in steps may refuse the field; leave Effort empty for it.

The agent is the entry whose module calls `company_model()`, so an inner agent of a workflow uses its workflow's Effort.

## How Agno reads it

Agno reads the table and every Effort every minute, and at start, in a thread of its own
(`agno-image/hub_agno/model_servers.py`). A change works within a minute, with no deploy and no restart. Each call
reads the list Agno read last. When a read fails (the ERP is down or busy), Agno logs why and keeps the last list.

The read is `GET /api/method/hub_erp.ai_settings.model_servers.model_servers`, at `ERP_URL` (empty:
`http://erpnext:8080`, the stack's ERP). It gives the keys, so only Agno may make it:

- **Agno's own key.** An Ed25519 key that the ERP derives from the site's encryption key, as it derives the
  [run note](ai-agent-rights/run-note.md) key, with a label of its own, so the site stores no new secret and Agno's key
  cannot sign a run note. `just erpnext setup` prints its 32-byte seed in base64 and writes it to
  `AGNO_ERP_SIGNING_KEY` ([Secrets: Agno](../secrets/agno.md)) when the stack has Agno.
- **The note.** Each read sends a JWT that Agno signs with that key, in the `X-Hub-Agno-Note` header: `sub` `agno`,
  `aud` `hub-erp`, valid for 60 seconds (`hub_erp/ai_settings/agno_key.py`).
- **The check.** The method is open to a guest, so no ERP user or key is needed. It checks the note with the key's
  public half and answers 401 to a call with no note, a changed or old note, or a note another key signed. It reads
  nothing before the check.

Without `ERP_SIGNING_KEY`, Agno does not read the list, and a run of an agent that uses `company_model()` fails with
"No model server". An AgentOS with no such agent needs no key.

A changed site encryption key changes Agno's key: run `just erpnext setup` again, then restart Agno.

## The move from the env keys

The company's model was `AGNO_MODEL_BASE_URL`, `AGNO_MODEL_API_KEY` and `AGNO_MODEL_ID`. Agno no longer reads them.
The one-time move is in [Upgrading](upgrading.md#the-model-key-moves-to-ai-settings).
