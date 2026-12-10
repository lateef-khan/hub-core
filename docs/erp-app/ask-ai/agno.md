# Ask AI: the agent in Agno

How the [Ask AI panel](index.md) talks to the company's agents in [Agno](../../agno/index.md). Agno has no port on the
host. The ERP checks the person first and signs a pass for one run. Then the browser posts that run to Agno through
the ERP's own nginx, and Agno streams the answer straight back. The ERP's server is busy for milliseconds, not for the
whole answer.

Agno is a service of the ERP app, in the ERP's own compose project. The backend, the frontend's nginx and the
workers (for the [agent runs](../../agno/erp-jobs.md)) reach it at `http://agno:7777` on the project's small internal
`agno` network. Agno is not on the project's default network, so it cannot reach the ERP's database or its Redis. It
reaches the ERP only through the ERP's web address, `http://erpnext:8080` on the edge network, with each agent's own
key. The backend is not on
the shared edge network, so no other app and not the tunnel can reach its port. Gunicorn trusts every caller's forwarded
headers (`FORWARDED_ALLOW_IPS: "*"`). Only the ERP's own containers and Agno reach its port. That is accepted because
Agno runs Hub Core's image and the company's own agents.

## Turn it on

1. The stack has Agno (`agno` in its apps). Agno serves each agent of its `agents.json` over AG-UI at `/ask/<name>/agui`. The
   company app lists the agent in `hub_erp_agents` ([AI agents](../ai-agents.md)), so it has an AI Agent record, and
   an admin gives the record its Ask AI roles. The ERP image installs hub_erp with its
   own Python packages, `agno` among them ([install.md](../install.md)); a company Dockerfile that still has
   `--no-deps` needs the edit in the ops kit README, "Agno", "Turn it on".
2. `just erpnext setup <env>`. Site setup's "Agno" step (`hub_erp/ask_ai/setup.py`) writes the site config key
   `hub_agno_url` (`http://agno:7777`). When one entry of `hub_erp_agents` has `"chat": True`, it also writes
   `hub_ask_ai_agent`: the chat offers that agent first. It writes the site's public key as
   `AGNO_JWT_VERIFICATION_KEY` in `secrets/<env>.env`.
3. `just erpnext up` (or `prod-up`) starts Agno after setup, so Agno takes the key.

With no Agno, both keys leave the site config and the chat says "Not connected yet". The page's answer from
`hub_erp.ask_ai.api.agents` carries `connected`, which picks the chat's agent.

## One run

How a question goes from the browser to Agno and back, and what each step checks: [One run](one-run.md).

## The old chats

The full page reads the person's own chats from Agno: [The old chats](old-chats.md).

## Why Agno's own check

Agno 3.3 checks a JWT itself (`AgentOS(authorization=...)`, `agno.os.authz`). So the ERP signs, and Agno and the ERP both
verify, with the same note. Agno gets only the public key: it can never make a note. Agno's shared `OS_SECURITY_KEY` is no
longer used: with JWT on, Agno ignores it.

Limits:

- Agno's AG-UI route needs the scope `agents:run`, which Agno gives for every agent: there is no per-agent scope there. So a
  note may also run another agent through Agno's REST routes. The browser cannot reach them: nginx passes on only
  `/ask-ai/<agent>`. And that agent's ERP calls fail, because the ERP refuses a note whose `act.sub` is not the calling
  agent.
- A run note may list nothing in Agno (`GET /agents` and `GET /sessions` give 403). An old-chats note may read sessions
  only; the ERP asks for the person's own ([The old chats](old-chats.md)).

## The stream and the server

What a streamed answer holds in gunicorn and nginx, as a test site measured it: [The stream and the server](stream.md).

## Tests

- `hub_erp/ask_ai/__tests__/test_api.py`: the agents a person is offered (none, one, two or more, and the ones the chat
  cannot talk to), who may ask which agent (a website user too), the site that is not connected, the start's note for
  the person, the agent, the thread and its own run, its address, and the old chats' routes.
- `agno-image/test/test_ask_ai.py`: Agno's check of the run against the note.
- `tests/ops-kit/api-ext-test.sh`: nginx passes a POST to `/ask-ai/<agent>` to Agno's AG-UI route with its note and
  body, without the cookies, and streams it.
- `hub_erp/external_api/agno/__tests__/test_client.py`: `AgnoChats` on a real AgentOS of Agno 3.3.0 lists only the
  person's chats with the agent, shows a chat's questions and answers, and refuses another person's chat.
- `hub_erp/ask_ai/__tests__/test_setup.py`: the setup step.
- `frontend/src/pages/ask_ai/main.test.js`: the connected chat's start and run and its streamed answer, the start
  route's refusal, Agno's refusal, a stopped answer, a broken stream, and the page that goes with each run.
- `agno-image/test/`: the image side ([agno-image/README.md](../../../agno-image/README.md)).
