# phone settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_PHONE_MODEL` | The Open WebUI model that answers callers (required) |
| `OPENWEBUI_PHONE_WEBHOOK_SECRET` | OpenAI's signing secret for the incoming-call webhook (`whsec_...`, required) |
| `OPENWEBUI_PHONE_FILE` | Path of the company's `voice/phone.yaml` (required) |
| `OPENWEBUI_PHONE_INSTRUCTIONS_FILE` | Path of the file that tells the voice what to be (required) |
| `OPENWEBUI_PHONE_GREETING_FILE` | Path of the file that holds what the voice says first (required) |
| `OPENWEBUI_PHONE_FALLBACK_NUMBER` | The number written to Chatwoot for a caller whose own does not come through, such as `+12015550100` (required) |
| `OPENWEBUI_PHONE_ANSWER_WAIT_SECONDS` | How long one answer may take before the caller is told it failed, `120` by default |
| `OPENWEBUI_PHONE_FALLBACK_MODELS` | Optional. The provider models, as a comma list, whose hidden copies of the phone agent are asked in this order when the agent fails (after one more try of the agent itself when it failed within 10 s; none after a timeout or a later failure), within 30 s in all. Name the same models as the agent's `fallback_models` in `agents.yaml`, which is what makes the copies. When every ask fails, the caller is put through to a person on the failure line (`transfer.failure_extension`, else the department `operator` of `departments`), or told sorry when neither is set. Blank: no copies are asked. The log and `/health` say which are set |
| `OPENAI_API_KEY` | Shared name; the key that accepts and ends calls (required) |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token: finds and makes the caller's contact and conversation and lists the teams (required) |
| `CHATWOOT_BOT_TOKEN` | Shared name; the agent bot's token: writes the call's lines and notes, sets the team and opens the conversation, so Chatwoot shows the bot as the sender (required) |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PAT`, `GOTO_ACCOUNT_KEY` | Shared names; GoTo's keys, needed only when `transfer.mode` is `goto` (the call log reads the token as `GOTO_PERSONAL_ACCESS_TOKEN`) |

The calls are written in the inbox that the company's inbox file says `phone` for (`OPENWEBUI_HUB_INBOX_FILE`,
[inboxes](../inboxes.md)), found in Chatwoot by its name; without one the phone is off.

Only the webhook (`POST /phone/webhook` on the public port) faces the internet; it refuses a
request whose signature is wrong. The tools (`POST /phone/tool` on the private port, body
`{ chat_id, name, args }`) are for the private network only.
