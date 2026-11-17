# webchat settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_WEBCHAT_MODEL` | The Open WebUI model that answers visitors (required) |
| `OPENWEBUI_WEBCHAT_WEBSITE_INBOX` | The id of the Chatwoot Web chat inbox (required); webchat answers only that inbox and ignores the events of every other inbox the agent bot is in. In the ops kit, set `OPENWEBUI_DESK_WEBSITE_INBOX` in `secrets/<env>.env` instead (the id of an inbox the company makes in Chatwoot); compose passes that one value here, and a value set under this name in the secrets file is ignored |
| `OPENWEBUI_WEBCHAT_CHAT_IDLE_MINUTES` | A chat idle for longer than this is deleted by the sweep, `60` by default |
| `OPENWEBUI_WEBCHAT_ANSWER_WAIT_SECONDS` | How long one answer may take before the visitor gets the "something went wrong" text, `120` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to read the history and teams and to change contacts (required) |
| `CHATWOOT_BOT_TOKEN` | The agent bot's token, to post answers and to hand a chat to staff (required) |

webchat also needs `OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`. Chatwoot's agent bot posts to
`POST /webchat/chatwoot` on the private port (the bot's URL is `OPENWEBUI_WEBCHAT_BOT_URL` in the secrets
file, `http://hub-agents:8801/webchat`). The Open WebUI tool posts `{ chat_id, name, args }` to
`POST /webchat/tool`. Both are for the private network only.

### The web chat hand-off

`request_human(summary, team_id, contact_fields)` hands the chat to a person. The model writes the whole private
note, from a template in its documents, and passes it as `summary` (the name stays, so a company's Open WebUI tool
keeps working). The program posts it as the private note of the conversation just as it is: no heading or other
word is added. The note carries the hidden pair `hub_core_note: transfer`, the same as a phone transfer note.
A blank note is refused before anything changes: no team, no contact field, no status change and no note, and the
model is told to write the note and call again. Otherwise the program sets the team (when one is given), saves the
contact fields that exist, opens the conversation, then posts the note, so the Desk sounds for it. A team, field or
note that Chatwoot refuses is logged and skipped; opening the conversation is the one step that must work.
