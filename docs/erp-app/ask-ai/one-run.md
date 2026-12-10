# Ask AI: one run

How one question of the [Ask AI chat](index.md) reaches an agent in [Agno](agno.md) and streams back.

## The steps

1. **The ERP checks and signs.** The chat's agent (`frontend/src/pages/ask_ai/ask_ai_agent.js`) posts the agent and the
   chat thread to `hub_erp.ask_ai.api.start`, signed in by the session and its CSRF token. The route
   (`hub_erp/ask_ai/api.py`) takes a signed-in person who is not a guest and not an agent user, with one of the Ask AI
   roles an admin set on that agent's [AI Agent record](roles.md), whose agent the ERP may run on Agno: `record_refusal`
   in `ai_agents/run_checks.py`, the check of the [agent runs](../../agno/erp-jobs.md) (an Agno agent, Listed, Enabled,
   Runs On `Agno`). Staff and website users pass the same check: a website user may ask only when an admin gave their
   role to the agent. The route chooses a new run id (two threads with one run id lose a paused run in Agno), and signs a
   [run note](../ai-agent-rights/run-note.md) for the person, the agent, the thread and that run. It answers with the
   run id, the note and the address `/ask-ai/<agent>`.
2. **The browser posts the run.** AG-UI's `HttpAgent` posts the AG-UI run to `/ask-ai/<agent>` with
   `Authorization: Bearer <note>`. The body has the route's run id, the thread, no tool and no user, and the
   page's `context` ([The page the agent is told](page-context.md)), which goes to Agno as it is. There is no
   CopilotKit runtime.
3. **nginx passes it on.** The ERP's nginx (`hub/erpnext/nginx/hub-nginx-entrypoint.sh`) sends a POST to
   `/ask-ai/<agent>` to Agno's AG-UI route, `http://agno:7777/ask/<agent>/agui`, with no buffering and without the
   ERP's cookies. Any other method gets 403. The agno compose file gives nginx the address (`HUB_AGNO_URL`); with no
   Agno, nginx has no such address.
4. **Agno checks the note against the run** (`agno-image/app/ask_runs.py`). It refuses with 403 a run that is not
   the one the note names: a note that is not a person's note for one run, for another agent, a run id or thread
   other than the note's, a browser tool, a user in the body other than the note's person, a note made more than 30
   seconds ago, or a run id that has started already. So the browser cannot choose the run id, add tools or act as
   someone else, and a note starts one run only.
5. **Agno runs it.** Agno's own JWT check verifies the note. The run is the person's (`sub`): Agno ignores a user id in
   the body, and another person's thread gives 404. The agent's ERP tools send the note on with each MCP call, and the
   ERP checks it again. The answer streams back through nginx as Agno writes it.

The note is in a header and an answer body only, never in an address, so no access log holds it.

## When it fails

- The start route refuses (no right, not connected): the chat shows the route's own message.
- Agno refuses the run, or cannot be reached: the chat says the assistant could not answer.
- The answer stops: nginx cuts an answer with no byte from Agno for 120 seconds (`PROXY_READ_TIMEOUT`). The chat keeps
  what came and says the assistant could not answer. A `RUN_ERROR` from Agno shows its message.
- CopilotKit's chat shows nothing for a failed run, so `ask_ai_agent.js` turns each of these into the assistant's answer.

