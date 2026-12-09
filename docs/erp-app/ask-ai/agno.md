# Ask AI: the agent in Agno

How the [Ask AI side panel](index.md) talks to the company's agent in [Agno](../../agno/index.md). The browser never reaches
Agno, which has no port on the host: the ERP's Ask AI route is between them.

The ERP's backend reaches Agno on the stack's `ask-ai` Docker network (`<stack>-ask-ai`), which only the backend, the long
queue worker (for the [agent runs](../../agno/erp-jobs.md)) and Agno join. The backend is not on the shared edge network, so
no other app and not the tunnel can reach its port. The ERP's and Agno's recipes create the network, and no `down`
deletes it. Gunicorn trusts every caller's forwarded headers (`FORWARDED_ALLOW_IPS: "*"`). Only three reach its port: the
frontend, on the project's own network, and Agno and the ERP's own long queue worker, on `ask-ai`. That is accepted
because Agno runs Hub Core's image and the company's own agents.

## Turn it on

1. The stack has the `agno` app. In `agno/agents/__init__.py` the company names one agent of `AGENTS` as the chat's:
   `ASK_AI = helper`. Its id must be lower-case letters, digits, `-` and `_`. The ERP image installs hub_erp with its
   own Python packages, `agno` among them ([install.md](../install.md)); a company Dockerfile that still has
   `--no-deps` needs the edit in the ops kit README, "Agno", "Turn it on".
2. `just erpnext setup <env>`. It asks `just agno ask-ai` for the agent, and site setup's "Agno" step
   (`hub_erp/ask_ai/setup.py`) writes the site config keys `hub_agno_url` (`http://agno:7777`) and `hub_ask_ai_agent`. It
   also writes the site's public key as `AGNO_JWT_VERIFICATION_KEY` in `secrets/<env>.env`.
3. `just agno up` (or `prod-up`), so Agno takes the key.

With no `agno` app, both keys leave the site config. With no `ASK_AI`, `hub_ask_ai_agent` does (`hub_agno_url` stays for
the [agent runs](../../agno/erp-jobs.md)). Either way the chat says "Not connected yet". The boot carries
`hub_ask_ai_connected` (`ask_ai/api.py`, `extend_boot`), which picks the chat's agent.

## One run

1. The chat's agent (`frontend/src/pages/ask_ai/ask_ai_agent.js`, AG-UI's `HttpAgent`) posts the AG-UI run to
   `/api/method/hub_erp.ask_ai.api.run`, signed in by the Desk session and its CSRF token. There is no CopilotKit runtime.
2. The route (`hub_erp/ask_ai/api.py`) takes only a person signed in to the Desk: a System User that is not an agent user,
   with one of the Ask AI roles an admin set on the agent's [AI Agent record](../ai-agents.md#ask-ai-roles). It reads the body (`ask_ai/types/run_input.py`) and sets three things itself: a new `runId` (two threads with one run id
   lose a paused run in Agno), `tools` empty, and `forwardedProps.user_id`, the person.
3. It signs a [run note](../ai-agent-rights/run-note.md) for the person and the agent, and posts the run to Agno's AG-UI
   route, `<hub_agno_url>/ask/<agent>/agui`, with `Authorization: Bearer <note>`.
4. Agno's own JWT check verifies the note. The run is the person's (`sub`): Agno ignores a user id in the body, and another
   person's thread gives 404. The agent's ERP tools send the note on with each MCP call, and the ERP checks it again.
5. The route hands Agno's answer to the browser as it streams (`text/event-stream`, `X-Accel-Buffering: no`, so nginx
   does not hold it).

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
- A note may list nothing in Agno (`GET /agents` and `GET /sessions` give 403).

## The stream and the server

Checked on a test site with the stack's nginx and gunicorn (2 workers of 4 threads, `gthread`, the image's defaults):

- The answer streams through both: parts 2 seconds apart reach the browser 2 seconds apart.
- Each open chat holds one gunicorn thread, and its database connection, until the answer ends. Each run also makes 5
  short MCP calls back to the ERP, and each needs a thread too. Threads belong to a worker, so a call can wait in a full
  worker while the other has a free thread. Six chats at once ran as fast as one (20 seconds). With seven or eight, tool
  calls waited, and the same answers took 30 to 72 seconds. Other pages stayed fast.
- gunicorn's `--timeout 120` does not stop a long stream: with `gthread` it watches the worker, not one request.
- A site config change reaches the running ERP within 60 seconds (the framework keeps it in memory that long).

More open chats than that need more gunicorn threads (`GUNICORN_THREADS`, `GUNICORN_WORKERS` on the backend).

## Tests

- `hub_erp/ask_ai/__tests__/test_api.py` (Agno is httpx's `MockTransport`): who may ask, the site that is not connected,
  the body that is not a run, the note's claims, the server's run id, no browser tool, the streamed answer, Agno refusing
  or not reached, and an answer that stops.
- `hub_erp/ask_ai/__tests__/test_setup.py`: the setup step.
- `frontend/src/pages/ask_ai/main.test.js`: the connected chat's call and its streamed answer, a refusal, a stopped answer.
- `agno-image/test/`: the image side ([agno-image/README.md](../../../agno-image/README.md)).
