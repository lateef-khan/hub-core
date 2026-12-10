# Secrets: Open WebUI and the hub program

The keys of the `open-webui` app. Labels are in [index.md](index.md). Telemetry, the doc router, the Hub terminal
and the Microsoft 365 mail server: [open-webui-extras.md](open-webui-extras.md).

`just open-webui` strips the `OPENWEBUI_` prefix. The hub program reads a feature's settings as
`OPENWEBUI_<FEATURE>_<NAME>` and what the whole program shares as `OPENWEBUI_HUB_<NAME>` (`rust/README.md` and
[docs/rust/](../rust/index.md)); compose maps these keys to them. A feature whose required setting is empty
stays off, and the others run: `just open-webui up` says which and why.

## Address and ports

- `OPENWEBUI_HOST_PORT`: Dev: empty for 3080. The port on this machine; prod has none.
- `OPENWEBUI_PUBLIC_URL`: Dev: empty for `http://localhost:<OPENWEBUI_HOST_PORT, or 3080>`. Required in prod:
  `https://chat.<domain>`, with no slash at the end. Also the address of the ERP OAuth client `open-webui`,
  which `just erpnext front-door-setup` makes, and an origin that Open WebUI lets browsers call from (its
  `CORS_ALLOW_ORIGIN`, with `CHATWOOT_FRONTEND_URL`, the desk); on dev it takes the same default.
- `OPENWEBUI_ERP_INTERNAL_URL`: Optional. The address the hub program's container reaches the ERP at, such as
  `http://erpnext:8080` (the ERP app on the shared network). Empty: `ERPNEXT_HOST_NAME`. desk makes its server
  calls to the ERP there, and still sends staff's browsers to `ERPNEXT_HOST_NAME` to sign in. Open WebUI
  always uses `ERPNEXT_HOST_NAME`: every address in the ERP's sign-in document is the public one, so its
  container must reach that address, and on dev a `*.localhost` `ERPNEXT_HOST_NAME` means no ERP sign-in to
  Open WebUI.

## Open WebUI

- `OPENWEBUI_WEBUI_SECRET_KEY`: Generated. Signs everyone's session. Compose refuses to start without it, and
  Open WebUI never makes its own, so a replaced container does not sign everyone out. Never change it.
- `OPENWEBUI_DATABASE_URL`: Generated in prod. Open WebUI's role, password and database on the shared server
  in `postgres/`. Dev: empty for `postgres://openwebui:openwebui@postgres:5432/openwebui`.
- `OPENWEBUI_OAUTH_CLIENT_SECRET`: Generated. The secret of the ERP OAuth client `open-webui`;
  `just erpnext front-door-setup` gives the same value to the client.
- `OPENWEBUI_OAUTH_ALLOWED_ROLES`: You fill. The ERP roles that may sign in to Open WebUI, separated by
  commas. They are `hub_erp_roles` in the company app's `hooks.py`.
- `OPENWEBUI_OAUTH_ADMIN_ROLES`: You fill. The roles that are administrators in Open WebUI, separated by commas.
- `OPENWEBUI_SETUP_TOKEN`: You fill. An Open WebUI administrator's API key (Settings > Account > API keys),
  for `just open-webui setup`. Sign in as an administrator once to make it.
- `OPENWEBUI_HUB_TOKEN`: Set by `just open-webui setup`. The API key of the one account, `hub`, that the chats
  and phone sign in as. Both are off until it is set.
- `OPENWEBUI_HUB_PASSWORD`: Set by `just open-webui setup`. The password of the same account. The program
  signs in with it for the live socket that carries the answers, because an API key joins no room there.
  Setup makes it once and keeps it: do not edit it. To start over, empty it and run setup again.
- `OPENWEBUI_HUB_AGNO_URL`, `OPENWEBUI_HUB_AGNO_KEY`: Optional: [agno-switch](../rust/agno-switch.md).
- `OPENWEBUI_PHONE_MODEL`: Optional. The Open WebUI model that answers the phone. Empty: `phone`. The model
  of each chat is in `chatwoot/inboxes.tsv`.

`just open-webui setup` never sets the company's own Open WebUI settings
([docs/rust/setup/what-setup-sets.md](../rust/setup/what-setup-sets.md)): the embedding engine and model, the
agent models and the task model, web search, the PGVector database and the document readers. Open WebUI
v0.13.0 reads such an environment variable only when it starts on an empty database; change them afterwards
in the admin panel.

## Uploaded files (S3)

Required in prod: Open WebUI keeps uploaded files in a bucket (Backblaze B2 or any S3 service), not on the
server. A bucket for Open WebUI only, and a key with read and write on it. Dev keeps files on a local volume.

- `OPENWEBUI_S3_ENDPOINT_URL`: with https://, such as `https://s3.us-west-004.backblazeb2.com`.
- `OPENWEBUI_S3_REGION_NAME`, `OPENWEBUI_S3_BUCKET_NAME`: the bucket's region and name.
- `OPENWEBUI_S3_ACCESS_KEY_ID`, `OPENWEBUI_S3_SECRET_ACCESS_KEY`: You fill.

## Phone

- `OPENWEBUI_PHONE_WEBHOOK_SECRET`: You fill. OpenAI's signing secret for the incoming-call webhook, `whsec_...`.
- `OPENWEBUI_PHONE_FALLBACK_NUMBER`: You fill. The number written to Chatwoot for a caller whose own does not
  come through, such as `+12015550100`.

## Call log and GoTo webhook (calls)

- `OPENWEBUI_CALLS_ENABLED`: true turns the call log on. Only one hub program may copy calls into Chatwoot at
  a time.
- `OPENWEBUI_CALLS_WEBHOOK_SECRET`: Generated. A long random value in the webhook path `/goto/webhook/<secret>`.
- `OPENWEBUI_CALLS_PUBLIC_URL`: You fill. The public address of the hub program. It must end in `/calls`, such
  as `https://hub.<domain>/calls`: the program refuses any other path. The tunnel sends the whole host to
  port 8800 of hub-agents.
- `OPENWEBUI_CALLS_CHANNEL_NICKNAME`: You fill. The name of the program's GoTo channel.
- `OPENWEBUI_CALLS_FALLBACK_TEAM_ID`, `OPENWEBUI_CALLS_CATCH_UP_FROM`, `OPENWEBUI_CALLS_TIME_ZONE`: the call
  log's settings, in [docs/rust/](../rust/index.md).

## GoTo call stats (goto-call-stats)

- `OPENWEBUI_GOTO_CALL_STATS_TOKEN`: Optional. Empty for Claude custom connectors, which cannot send a token.
- `OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL`: Generated in prod. Dev: empty for the `goto_call_stats` database.
- `OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS` (blank keeps it off), `OPENWEBUI_GOTO_CALL_STATS_TIME_ZONE`: in
  [docs/rust/goto-call-stats/index.md](../rust/goto-call-stats/index.md).

## Chatwoot sign-in (desk)

desk stays off until `OPENWEBUI_DESK_ROLE` and `OPENWEBUI_DESK_PUBLIC_URL` are set.

- `OPENWEBUI_DESK_CLIENT_SECRET`: Generated. The secret of the ERP OAuth client `desk`.
- `OPENWEBUI_DESK_ROLE`: You fill. The ERP role that gives access to Chatwoot. Several names, separated by
  commas, let in a user who holds any one of them.
- `OPENWEBUI_DESK_PUBLIC_URL`: You fill. Where staff reach the desk program from outside,
  `https://desk.<domain>` (the same host as `CHATWOOT_FRONTEND_URL` when the tunnel sends `/desk/*` to desk).
  `just erpnext front-door-setup` makes the ERP OAuth client `desk` with the redirect `<this>/desk/callback`.
- `OPENWEBUI_DESK_ERP_API_KEY`, `OPENWEBUI_DESK_ERP_API_SECRET`: Set by `just erpnext setup` on a stack with
  the `erpnext` app; you fill them otherwise. The key and secret of an ERP API user that may read User
  (`hub-api@erp.invalid`): desk's sweep reads the users with it.

## Shared names

The hub program reads these under the same names as the services' own SDKs and docs.

- `OPENAI_API_KEY`: You fill. The key that makes the embeddings, and accepts and ends phone calls.
- `QDRANT_API_KEY`: You fill. The key of the card store.
- `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PERSONAL_ACCESS_TOKEN`, `GOTO_ACCOUNT_KEY`: You fill. GoTo's
  OAuth client (with the Personal Access Token grant), the token, and the account. calls stays off until
  they are set; a stack without GoTo leaves all four empty.
