# Ask AI: the agent in Agno

How the [Ask AI panel](index.md) talks to the company's agents in [Agno](../../agno/index.md). The browser never reaches
Agno, which has no port on the host: the ERP's Ask AI route is between them.

The ERP's backend reaches Agno on the stack's `ask-ai` Docker network (`<stack>-ask-ai`), which only the backend, the long
queue worker (for the [agent runs](../../agno/erp-jobs.md)) and Agno join. The backend is not on the shared edge network, so
no other app and not the tunnel can reach its port. The ERP's and Agno's recipes create the network, and no `down`
deletes it. Gunicorn trusts every caller's forwarded headers (`FORWARDED_ALLOW_IPS: "*"`). Only three reach its port: the
frontend, on the project's own network, and Agno and the ERP's own long queue worker, on `ask-ai`. That is accepted
because Agno runs Hub Core's image and the company's own agents.

## Turn it on

1. The stack has the `agno` app. Agno serves each agent of `AGENTS` whose id is lower-case letters, digits, `-` and `_`
   over AG-UI at `/ask/<id>/agui`. The company app lists the agent in `hub_erp_agents` ([AI agents](../ai-agents.md)),
   so it has an AI Agent record, and an admin gives the record its Ask AI roles. The ERP image installs hub_erp with its
   own Python packages, `agno` among them ([install.md](../install.md)); a company Dockerfile that still has
   `--no-deps` needs the edit in the ops kit README, "Agno", "Turn it on".
2. `just erpnext setup <env>`. Site setup's "Agno" step (`hub_erp/ask_ai/setup.py`) writes the site config key
   `hub_agno_url` (`http://agno:7777`). When `agno/agents/__init__.py` names one agent as `ASK_AI` (`just agno ask-ai`),
   it also writes `hub_ask_ai_agent`: the chat offers that agent first. It writes the site's public key as
   `AGNO_JWT_VERIFICATION_KEY` in `secrets/<env>.env`.
3. `just agno up` (or `prod-up`), so Agno takes the key.

With no `agno` app, both keys leave the site config and the chat says "Not connected yet". The page's answer from
`hub_erp.ask_ai.api.agents` carries `connected`, which picks the chat's agent.

## One run

1. The chat's agent (`frontend/src/pages/ask_ai/ask_ai_agent.js`, AG-UI's `HttpAgent`, one per agent) posts the AG-UI
   run to `/api/method/hub_erp.ask_ai.api.run?agent=<name>`, signed in by the session and its CSRF token. There is no
   CopilotKit runtime.
2. The route (`hub_erp/ask_ai/api.py`) takes a signed-in person who is not a guest and not an agent user, with one of the
   Ask AI roles an admin set on that agent's [AI Agent record](../ai-agents.md#ask-ai-roles), whose agent the ERP may
   run on Agno: `record_refusal` in `ai_agents/run_checks.py`, the check of the [agent runs](../../agno/erp-jobs.md)
   (an Agno agent, Listed, Enabled, Runs On `Agno`). Staff and website users pass the same check: a website user may ask only when an admin gave
   their role to the agent. It reads the body (`ask_ai/types/run_input.py`) and sets three things itself: a new
   `runId` (two threads with one run id lose a paused run in Agno), `tools` empty, and `forwardedProps.user_id`, the
   person.
3. It signs a [run note](../ai-agent-rights/run-note.md) for the person and the agent, and posts the run to Agno's AG-UI
   route, `<hub_agno_url>/ask/<agent>/agui`, with `Authorization: Bearer <note>`.
4. Agno's own JWT check verifies the note. The run is the person's (`sub`): Agno ignores a user id in the body, and another
   person's thread gives 404. The agent's ERP tools send the note on with each MCP call, and the ERP checks it again.
5. The route hands Agno's answer to the browser as it streams (`text/event-stream`, `X-Accel-Buffering: no`, so nginx
   does not hold it).

## The old chats

The full page reads the person's own chats from Agno: [The old chats](old-chats.md).

## When it fails

- Before the stream starts (Agno refuses, or cannot be reached), the route answers with the framework's error (503), and
  the chat shows its message.
- When the answer stops (no byte from Agno for 110 seconds), the route ends the stream with AG-UI's `RUN_ERROR`, and the
  chat shows why. nginx in front of the ERP cuts a quiet answer at 120 seconds with no end, so the route stops first.
- CopilotKit's chat shows nothing for a failed run, so `ask_ai_agent.js` turns both into the assistant's answer.

## Why Agno's own check

Agno 3.3 checks a JWT itself (`AgentOS(authorization=...)`, `agno.os.authz`). So the ERP signs, and Agno and the ERP both
verify, with the same note. Agno gets only the public key: it can never make a note. Agno's shared `OS_SECURITY_KEY` is no
longer used: with JWT on, Agno ignores it.

Limits:

- Agno's AG-UI route needs the scope `agents:run`, which Agno gives for every agent: there is no per-agent scope there. So a
  note may also run another agent through Agno's REST routes. That agent's ERP calls still fail, because the ERP refuses a
  note whose `act.sub` is not the calling agent.
- A run note may list nothing in Agno (`GET /agents` and `GET /sessions` give 403). An old-chats note may read sessions
  only; the ERP asks for the person's own ([The old chats](old-chats.md)).

## The stream and the server

What a streamed answer holds in gunicorn and nginx, as a test site measured it: [The stream and the server](stream.md).

## Tests

- `hub_erp/ask_ai/__tests__/test_api.py` (Agno is httpx's `MockTransport`): the agents a person is offered (none, one,
  two or more, and the ones the chat cannot talk to), who may ask which agent (a website user too), the site that is not
  connected, the body that is not a run, the note's claims, the server's run id, no browser tool, the streamed answer,
  Agno refusing or not reached, an answer that stops, and the old chats' routes.
- `hub_erp/external_api/agno/__tests__/test_client.py`: `AgnoChats` on a real AgentOS of Agno 3.3.0 lists only the
  person's chats with the agent, shows a chat's questions and answers, and refuses another person's chat.
- `hub_erp/ask_ai/__tests__/test_setup.py`: the setup step.
- `frontend/src/pages/ask_ai/main.test.js`: the connected chat's call and its streamed answer, a refusal, a stopped answer.
- `agno-image/test/`: the image side ([agno-image/README.md](../../../agno-image/README.md)).
