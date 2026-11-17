# Upgrading from the five programs

A company's own files are not rewritten by an upgrade, so change these things by hand (the starter
files show the new values), then run `just open-webui setup`:

1. `agents.yaml`: `service_accounts: [hub]` in place of `[glue, sideband]`. Setup writes
   `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD` (the program needs both), removes the two old accounts, and the old `OPENWEBUI_GLUE_TOKEN` and
   `OPENWEBUI_SIDEBAND_TOKEN` keys can be deleted from `secrets/<env>.env`.
2. `agents.yaml`: `servers.kb.url` is `http://hub-agents:8801/kb/mcp` (the old `http://kb:8791/mcp` has no host).
3. `agents.yaml`: list the `Service accounts` group in the `groups` of the guest and phone agents, else the
   `hub` account gets "Model not found". Also set the `url` valve of the two Python tools in Open WebUI to
   `http://hub-agents:8801/chat/tool` and `http://hub-agents:8801/phone/tool`.
4. `secrets/<env>.env`: `OPENWEBUI_CHAT_BOT_URL=http://hub-agents:8801/chat`, then `just chatwoot setup`, so the
   agent bot posts to the new host.
5. The tunnel and the callers: the Cloudflare rows go to `http://hub-agents:8800` (the whole hub host, and
   `/desk/*` on Chatwoot's host), the voice provider's webhook address ends in `/phone/webhook`, and
   `OPENWEBUI_CALLS_PUBLIC_URL` is `https://<hub host>/calls` (the old address without `/calls` has no route
   and calls stays off, naming the variable).
6. `open-webui/kb.yaml`: the `qdrant:` key becomes `store:` with `kind: qdrant` added, and the `embeddings:`
   key becomes `provider:` with `kind: openai` added ([kb](kb.md)). A kind that is not built is refused.
7. An agent with `terminal: true` lists `skills: [excel-and-charts]`: the skill moved out of the terminal
   image into Open WebUI's skills ([setup](setup.md#skills-and-pinned-parts)).
8. An agent that ran on another model than the others, or at a lower reasoning effort, in the old setup (set
   by hand in Open WebUI's admin screens): give it `base_model:` and `effort:` in `agents.yaml`
   ([setup](setup.md#a-model-and-a-reasoning-effort-for-one-agent)), so the choice is kept in git and applied at every setup. A choice made by hand is not read: setup
   puts back the model the file names, and takes away an effort the file does not name.
9. Run `just open-webui setup` again after upgrading to a version that has `effort:` (v0.15.0 wrote it as
   `reasoning_effort` on every connection). On a connection whose API type is Responses the provider
   refused that param and the agent failed with "Unsupported parameter: 'reasoning_effort'". Setup now
   writes the form the connection takes ([setup](setup.md#a-model-and-a-reasoning-effort-for-one-agent)) and removes the old param from a model that had it. No change to `agents.yaml` is needed.

Every name that changed, so nothing is missed in the company's files (`secrets/<env>.env`,
`compose.override.yaml`, `agents.yaml`, `kb.yaml`, the tunnel and the callers' addresses):

| Was | Is |
|---|---|
| the feature `glue` | `chat`: `/health` names it `chat` |
| the feature `sideband` | `phone`: `/health` names it `phone` |
| `OPENWEBUI_GLUE_<NAME>` | `OPENWEBUI_CHAT_<NAME>` (`CHAT_IDLE_MINUTES`, `ANSWER_WAIT_SECONDS`, `BOT_URL`) |
| `OPENWEBUI_GLUE_MODEL`, `OPENWEBUI_GLUE_WEBSITE_INBOX` | a line `<inbox name>	website	chat <model>	<site address>` in `chatwoot/inboxes.tsv` ([inboxes](inboxes.md)) |
| `OPENWEBUI_SIDEBAND_<NAME>` | `OPENWEBUI_PHONE_<NAME>` (`MODEL`, `WEBHOOK_SECRET`, `INSTRUCTIONS_FILE`, `GREETING_FILE`, `FALLBACK_NUMBER`, `ANSWER_WAIT_SECONDS`) |
| `OPENWEBUI_SIDEBAND_PHONE_FILE` | `OPENWEBUI_PHONE_FILE` |
| the compose variables `GLUE_<NAME>` | `CHAT_<NAME>` (`CHAT_IDLE_MINUTES`, `ANSWER_WAIT_SECONDS`) |
| the compose variables `SIDEBAND_<NAME>` | `PHONE_<NAME>` (`MODEL`, `ANSWER_WAIT_SECONDS`) |
| `POST /glue/chatwoot`, `POST /glue/tool` | `POST /chat/chatwoot`, `POST /chat/tool` |
| `POST /sideband/webhook`, `POST /sideband/tool` | `POST /phone/webhook`, `POST /phone/tool` |
| the Python tool valves `http://hub-agents:8801/glue/tool`, `.../sideband/tool` | `.../chat/tool`, `.../phone/tool` |
| `kb.yaml` `qdrant: { url, collection, vector }` | `store: { kind: qdrant, url, collection, vector }` |
| `kb.yaml` `embeddings: { model, dimensions }` | `provider: { kind: openai, model, dimensions }` |
| the skill `excel-and-charts` in the terminal image | a skill of Open WebUI, shipped in `hub/open-webui/skills/`; the agent lists it |
| the old ERPNext URL key in `secrets/<env>.env` | `ERPNEXT_HUB_URL`: the Hub's public origin, `https://chat.<domain>`. `just erpnext front-door-setup` reads only the new key, so rename it before you run that recipe again |
