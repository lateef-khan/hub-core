# chat settings

The chat feature answers the people who write in the company's chat inboxes: the inboxes that
`chatwoot/inboxes.tsv` says `chat <model>` for ([inboxes](inboxes.md)), each with its own Open WebUI model, or
`chat agno:<agent>` for an agent of the Hub's AgentOS ([agno-switch](agno-switch.md)).
One chat is a list of one. The channel of the inbox does not matter: it answers any incoming message in a
`pending` conversation of a chat inbox, and ignores the events of every other inbox the agent bot is in.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_HUB_INBOX_FILE` | Shared name; the company's inbox file, which lists the chats (required) |
| `OPENWEBUI_CHAT_CHAT_IDLE_MINUTES` | A chat or an Agno session idle for longer than this is deleted, `60` by default |
| `OPENWEBUI_CHAT_ANSWER_WAIT_SECONDS` | How long one answer may take before the visitor gets the "something went wrong" text, `120` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to find the inboxes, read the history and teams and change contacts (required) |
| `CHATWOOT_BOT_TOKEN` | The agent bot's token, to post answers and to hand a chat to staff (required) |

The feature is off when the inbox file lists no `chat` inbox. It also needs `OPENWEBUI_HUB_URL`,
`OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`. Chatwoot's agent bot posts to `POST /chat/chatwoot` on
the private port (the bot's URL is `OPENWEBUI_CHAT_BOT_URL` in the secrets file, `http://hub-agents:8801/chat`).
The Open WebUI tool posts `{ chat_id, name, args }` to `POST /chat/tool`; on the Agno path `chat_id` is the Agno session. Both are for the private network only.

### The chat hand-off

`request_human(summary, team_id, contact_fields)` hands the chat to a person. The model writes the whole private
note, from a template in its documents, and passes it as `summary` (the name stays, so a company's Open WebUI tool
keeps working). The program posts it as the private note of the conversation just as it is: no heading or other
word is added. The note carries the hidden pair `hub_core_note: transfer`, the same as a phone transfer note.
A blank note is refused before anything changes: no team, no contact field, no status change and no note, and the
model is told to write the note and call again. Otherwise the program sets the team (when one is given), saves the
contact fields that exist, opens the conversation, then posts the note, so the Desk sounds for it. A team, field or
note that Chatwoot refuses is logged and skipped; opening the conversation is the one step that must work.
