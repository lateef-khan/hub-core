# Agno for the chat and the phone

The chat and the phone ask Open WebUI by default. Each chat inbox and the phone line can instead ask an agent of the
Hub's AgentOS ([agno-image/README.md](../../agno-image/README.md)), through the [`agno` crate](agno.md), signed with
the program's own key. Nothing is switched over: every inbox and the phone line stay on Open WebUI until their setting
names an Agno agent.

## The switch

| Where | Open WebUI (default) | Agno |
| --- | --- | --- |
| A chat inbox: who answers it, in `chatwoot/inboxes.tsv` ([inboxes](inboxes.md)) | `chat <model>` | `chat agno:<agent>` |
| The phone line: `OPENWEBUI_PHONE_MODEL` ([phone](phone/settings.md)) | `<model>` | `agno:<agent>` |

`<agent>` is the entry name of the agent in the ERP's `hub_erp_agents`. A value with no agent (`agno:`) stops the
feature and names the inbox or the setting. A change needs a restart of the program, as any change of the inbox file
does.

## What changes on the Agno path

- **One session per conversation or call.** The session's user is `chatwoot:<conversation>` for a chat and
  `call:<key>` for a call. Agno makes the session on its first run.
- **The chat's history.** The first question of a new session carries what was said before in the conversation, as
  `Visitor:` and `Us:` lines, in place of the seeded messages of an Open WebUI chat. The program keeps the sessions it
  opened in memory: after a restart a conversation opens a new session with its history. A session idle for longer
  than `OPENWEBUI_CHAT_CHAT_IDLE_MINUTES` is deleted in Agno at the next chat answer. The program's chat sweep also
  deletes, at start and every ten minutes, the Agno sessions of `chatwoot:` and `call:` users idle for longer than
  their rule, so a restart leaves none behind.
- **The call.** The warm-up sends the caller's number in the run's `metadata` (`caller_number`), which the agent's
  hooks and tools read and the model never sees. The session is deleted when the call ends. The phone asks no
  fallback agent on Agno, and a run that waits for a person's yes is a failure, so the caller goes to a person.
- **The tools.** `POST /chat/tool` and `POST /phone/tool` take the Agno session id as `chat_id`. The agent's own
  tools must post it; no agent of the Hub has such a tool yet.
- **Telemetry.** Each run carries the turn's `traceparent`, so Agno's trace joins the chat turn or the call.

## Settings

| Setting | Meaning |
| --- | --- |
| `OPENWEBUI_HUB_AGNO_URL` | Agno's address from the program, `http://agno:7777` on the stack's edge network. Needed only when an inbox or the phone line names an Agno agent |
| `OPENWEBUI_HUB_AGNO_KEY` | The program's own Ed25519 private key, PKCS#8 PEM, on one line with each line break written `\n` |
| `AGNO_PROGRAM_JWT_VERIFICATION_KEY` | The public half, one OpenSSH line. Agno gets it as `PROGRAM_JWT_VERIFICATION_KEY` and checks the program's run notes with it beside the ERP's key. `just erpnext setup` writes it to the site config as `hub_agno_program_key`, so the ERP takes the program's note on the agent's tool calls ([run note](../erp-app/ai-agent-rights/run-note.md)) |

A feature whose inbox or line names an Agno agent is off until the first two are set, and `/health` names the
missing one.

## Turn it on once for a stack

Make the key pair on your own computer, and keep the private key only in the secrets file:

```sh
openssl genpkey -algorithm ed25519 -out hub-program.pem
awk '{printf "%s\\n", $0}' hub-program.pem   # the value of OPENWEBUI_HUB_AGNO_KEY, in double quotes
ssh-keygen -y -f hub-program.pem             # the value of AGNO_PROGRAM_JWT_VERIFICATION_KEY
rm hub-program.pem
```

Set `OPENWEBUI_HUB_AGNO_URL`, `OPENWEBUI_HUB_AGNO_KEY` and `AGNO_PROGRAM_JWT_VERIFICATION_KEY` in
`secrets/<env>.env`. Run `just erpnext setup <env>`, start the ERP again so Agno reads its key, then start the
program again. Then name an agent for one inbox or the phone line.
