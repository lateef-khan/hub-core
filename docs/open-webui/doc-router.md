# The doc router

The doc router is a filter, `template/hub/<open-webui>/filters/doc_router.py`. Before each turn of an agent, it
picks the docs the person's message needs and puts them in `skill_ids`. Open WebUI then loads those docs before the
model starts, so the model does not have to call `view_skill` first.

Setup turns it on for every model, like every Hub Core filter. It routes only an agent with `serves:` in
`agents.yaml`. For every other model it does nothing.

## One turn

1. It reads the newest user message. It does nothing for an empty message or for the phone's warm-up message
   (`Warm-up: the call has started.`, [docs/rust/phone/warm-up.md](../rust/phone/warm-up.md)).
2. It finds the docs it may ask about. These are the docs the person may read (Open WebUI's group check), whose
   head names tools this agent has ([doc-heads](doc-heads.md)). It leaves out four kinds of doc:
   - a pinned doc;
   - a folder's own doc, because it loads with any doc under it;
   - a doc with neither `tools:` nor `tools_any:`;
   - a doc this chat has loaded already. A loaded doc has a `view_skill` call with an answer in the messages.
     Open WebUI v0.13.3 does not load such a doc again (`preload_skills` in `utils/middleware.py`), so a
     question about it is wasted.
3. When no doc is left, it makes no call.
4. It makes one Decisions call. The input is `The assistant serves <serves>.` and then the message. Each doc is one
   `predicate` question. The question's `name` is the doc id, and its `instructions` hold the doc's description.
5. Each doc whose probability is 0.5 or more is chosen. Its parent and the docs in its `needs:` load with it, but
   only the ones this agent may use. The chosen docs are added to the `skill_ids` the body already has.

The whole turn may take 2 seconds on a chat's first user message (the phone's warm-up does not count), and
1 second on a later one. The first message needs the most docs, and nothing for its chat is loaded yet. After
that time, or on any error, the router sets nothing and logs
`doc router: <model> no pick (<error>)`. The model then reads docs itself with `view_skill`. A turn that picks
logs `doc router: <model> [<doc ids>] in <seconds>s`.

The router does not skip short replies ("yes", "ok", "thanks") or a message that repeats an earlier one.
Production counts showed neither, and a "yes" can answer a question that needs a doc.

## The warm-up

Open WebUI makes the filter when it loads the filter's file. It does that at start when its model list cache
is on, and else at the first model list or chat. The router then warms up in the background, and asks no
question, so the warm-up costs nothing:

- It loads the tool names of each agent with `serves:`. After that a turn never waits for them: names older
  than 5 minutes are used once more while fresh ones load in the background.
- It opens the connection to the decision model with `GET <provider>/models`, through the LiteLLM client the
  Decisions call uses. That client keeps an idle connection for 15 seconds (LiteLLM's
  `AIOHTTP_KEEPALIVE_TIMEOUT`), so this helps a turn soon after the load.

It logs `doc router: warmed <n> agents in <seconds>s`, or `doc router: warm-up failed (<error>)`. With no key
it does nothing.

## `serves:` in `agents.yaml`

```yaml
agents:
  dealer:
    serves: dealers, signed in    # who the agent serves, in a few words
```

Setup saves it on the agent's model as `meta.serves`, and on the agent's fallback copies too. An agent
without the key has no `meta.serves`, and setup takes away one it saved before. Leave the key out on an
agent that a job asks, not a person, such as a mail drafter. That agent's docs stay as `pinned:` parts.

## Settings

The company sets these in `secrets/<env>.env`. `compose.yaml` passes them to Open WebUI.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_DOC_ROUTER_MODEL` | The decision model, as LiteLLM names it: `<provider>/<model>`. Default `openai/gpt-6-luna` |
| `OPENWEBUI_DOC_ROUTER_API_BASE` | The provider's address, such as a LiteLLM proxy. Blank: the provider's own |
| `OPENWEBUI_DOC_ROUTER_API_KEY` | The provider's key. Blank: `OPENAI_API_KEY`. With no key at all, the router is off |

The filter's valves in Open WebUI hold `first_seconds` (2.0, a chat's first message), `seconds` (1.0, a later
message), `threshold` (0.5) and `priority` (-1). The router runs
before the other filters, so it routes on the person's own words.

## LiteLLM

The call goes through the LiteLLM library (`litellm.adecisions`). The request keeps OpenAI's Decisions shape:
`model`, `input` and the `questions`. LiteLLM sends it to the provider the model names, so another decision
model needs only a new `OPENWEBUI_DOC_ROUTER_MODEL`, not new code.

LiteLLM is already in the Open WebUI image: compose runs `hub-open-webui`, the stock image plus LiteLLM
([open-webui-image/README.md](../../open-webui-image/README.md)), so a new container downloads nothing. The
filter's head still has `requirements: litellm==1.110.3`. Open WebUI runs `pip install` on that line each time
it starts and each time setup saves the filter, and pip finds the same version installed and skips it.
That line is the one place the version is written: the image build reads it. A stock Open WebUI image
without LiteLLM still works, because pip then downloads it from the Python package index. Change the
version in `tests/open-webui/requirements.txt` at the same time.

Two costs of LiteLLM:

- The first import takes about 5 seconds. It happens when Open WebUI first loads the filter, before any turn,
  so it is outside the 1-second limit. `LITELLM_LOCAL_MODEL_COST_MAP=True` keeps LiteLLM from fetching its
  price list from the internet at that moment.
- LiteLLM 1.110.3 needs `boto3` 1.43.117 or newer. Open WebUI v0.13.3 ships 1.42.62, so the image build
  updates `boto3`.

## A company filter with the same name

A company that has its own `filters/doc_router.py` must delete it, and take `doc_router` out of every
agent's `filters:`. Setup refuses two filters with one id ([docs/rust/setup/company-filters.md](../rust/setup/company-filters.md)).
