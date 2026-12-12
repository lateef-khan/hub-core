# The intent router

`hub_agno.intent` (`agno-image/hub_agno/intent/`) is a workflow that answers a caller's sentence fast. A small
classifier picks the intent. The company's ERP method and a template answer it, with no LLM. A sentence the router
cannot answer goes to an agent. The phone and the chat call it the same way.

## What a company writes

One package in its ERP app's `agents` package, and one entry of `hub_erp_agents`
([AI agents](../erp-app/ai-agents.md)). The ERP's build copies the package into the Agno image, as for any agent.

```python
from pathlib import Path

from hub_agno.intent import intent_router

WORKFLOW = intent_router("intent-router", Path(__file__).parent)
```

The entry is `{"name": "intent-router", "module": "<app>.agents.intent_router", "kind": "workflow"}`, with the rights
its ERP methods need. Its name is the first argument of `intent_router`. The router signs in to the ERP as that
entry, with `ERPNEXT_AGENT_AUTH_<NAME>`, and sends the request's run note. Its LLM is `company_model()`.

The package is the router's folder: `intents.yaml`, `templates/`, `docs/`, `prompt.md`, and maybe `facts.yaml` and
`channel/voice.md` or `channel/text.md`. What each file holds and what the check finds wrong is in
[agno-image/README.md](../../agno-image/README.md), "Commands". The shape of `intents.yaml` is
`hub_agno/intent/types/intent_config.py`; an unknown key fails.

The models are not in git. The image holds them at `/srv/agno/models/<name>/`: `intent/` scores the words, and
`yes_no/` reads the answer to a yes or no question. Each has `model.onnx`, `tokenizer.json` and `head.json`. How a
company trains and packs them: [A company's intent models](intent-models.md).

## How the AgentOS serves it

- `intent_router` checks the folder and the models when the module imports. A problem stops the import, so
  `python -m app.check` and the AgentOS's start fail and name each problem, not a live call.
- The workflow has no database of its own. The AgentOS gives it the one it has, which keeps a session's open
  question between sentences.
- The loader adds one route to each workflow that `intent_router` made: `POST /workflows/<name>/intent`. Other
  workflows get none.

## The calls

A channel makes two calls for each sentence, with the same session id: the call's id on the phone, the chat's id in
a chat.

1. While the caller still speaks, it posts the words so far to `/intent`, as often as it likes. The router scores
   them and starts the lookups the turn may need. It answers the caller nothing.
2. When the caller stops, it runs the workflow with Agno's own run route. The run reuses what step 1 started.

### `POST /workflows/<name>/intent`

The request is JSON:

| Field | What it is |
| --- | --- |
| `session_id` | Required. The session id of the run that follows, 1 to 255 characters |
| `text` | Required. The words so far, up to 4,000 characters |
| `caller` | Optional. The same caller the run sends (below). None: a customer on text |

The answer is JSON:

| Field | What it is |
| --- | --- |
| `intent` | The label the words score best |
| `score` | Its score, 0 to 1 |
| `slots` | The values of that intent's slots found in the words, slot name to value |
| `prefetching` | True when a lookup for the run started |

A lookup starts when the score reaches the intent's `prefetch_at` and the intent is for this caller: the intent's
ERP method, and for a transfer, the staff note. The note waits for 1 second with no new words. A slot check of
another intent starts when its value is in the words. A lookup is kept for 30 seconds, for this session and this
caller only, under the values it read. A later sentence with a new value starts a new one.

### The run

`POST /workflows/<name>/runs`, Agno's own route, as a form:

- `message`: the sentence.
- `session_id`: the same id as the `/intent` calls.
- `session_state`: `{"caller": {...}}`, on every run.
- `stream`: `true` sends the words the caller may hear as Agno `RunContent` events while the turn works.

The run's content is the turn's answer: `text` (the words for the caller, or none), `data` (the method's answer, or a
transfer's `action`, `department` and `note`), `intent`, `score`, `route` (`answer`, `ask` or `agent`), `prefetched`
(true when the turn used a lookup that `/intent` started), `no_match` and `seconds`.

### The caller

The channel that signed in sets it, never the person. An unknown field is refused.

| Field | What it is |
| --- | --- |
| `channel` | `voice` or `text`. Default `text` |
| `audience` | `customer` or `staff`. Default `customer` |
| `roles` | A staff caller's ERP roles |
| `phone` | The caller's phone number, when the channel knows it |
| `labels` | Which articles and facts are for this caller |
| `queue` | The queue the caller already picked. A transfer with no other department goes there |

### Sign-in and errors

Both calls sign in with a run note, as every call to the AgentOS does
([agno-image/README.md](../../agno-image/README.md)): `Authorization: Bearer <note>`. The note needs the scope
`workflows:<name>:run` or `workflows:run`, the same rule as the run route.

| Status | When |
| --- | --- |
| 200 | The words were scored |
| 401 | No note, or a note that is not valid |
| 403 | The note may not run this workflow |
| 404 | The workflow is not an intent router, or does not exist |
| 422 | The body is wrong: no `session_id`, a text over 4,000 characters, an unknown field. No lookup starts |

## Not yet

- Nothing calls the router yet. The phone and the chat stay on Open WebUI until the owner switches them.
- The company image does not copy the model image yet.
