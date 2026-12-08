# Secrets: the desk and Chatwoot

The keys of the `chatwoot` app. Labels are in [index.md](index.md).

## Desk

`just chatwoot setup` makes in Chatwoot what the Hub needs, and writes its tokens here. It always makes the
teams and the Platform App. It makes the inboxes that `chatwoot/inboxes.tsv` lists, and none when it lists
none; no inbox id goes into the env file.

With the `open-webui` app, the hub program finds each inbox by its name in the same file. What each feature
needs:

- the phone (`OPENWEBUI_PHONE_WEBHOOK_SECRET` is set) and the call log (`OPENWEBUI_CALLS_ENABLED` is true):
  an inbox answered by `phone`;
- the chats (`OPENWEBUI_CHAT_BOT_URL` is set): one inbox answered by `chat <model>` for each.

For any of them, setup makes the agent bot (they all post into Chatwoot as the bot) and connects it to the
inboxes of each feature that is on. So list the inboxes and turn a feature on first, then run setup (again).
The agent bot is for the Hub's features, in the `open-webui` app, so a stack without it gets none.

The `CHATWOOT_` keys of this section are the Hub's names for Chatwoot. `just chatwoot` leaves them out of
Chatwoot's own container.

- `CHATWOOT_URL`: You fill. Dev: `http://localhost:53000`. With `open-webui`, the AI programs run in
  containers, where localhost is the container itself, so for a Chatwoot on this machine (or an empty
  value in dev) they get `http://chatwoot:3000`, its address on the shared network.
- `CHATWOOT_ACCOUNT_ID`: You fill.
- `OPENWEBUI_CHAT_BOT_URL` (with `open-webui`): You fill, to turn the chats on:
  `http://hub-agents:8801/chat`. The chats are on the hub program's private port, not public; Chatwoot's
  worker reaches it on the shared network at that address. `just chatwoot setup` then points the agent
  bot's webhook at `<this>/chatwoot`. Empty: the bot's webhook is left as it is. Also set
  `CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK=true`: Chatwoot v4.18 sends a bot's webhook through its
  SafeFetch, which refuses a private address such as the program's. The flag also lets Chatwoot fetch
  other URLs on private addresses, so keep Chatwoot's attachment and webhook URLs to people you trust.
- `CHATWOOT_BOT_TOKEN` (with `open-webui`): Set by `just chatwoot setup`, for the phone, the call log or the
  chats. The agent bot's token.
- `CHATWOOT_PLATFORM_TOKEN`: Set by `just chatwoot setup`. The Platform App's token.

## Chatwoot

Compose passes each key to the container under the name after `CHATWOOT_`. Prod has no defaults and will not
start until every required setting is set.

### Address and ports

- `CHATWOOT_HOST_PORT`: Dev: empty for 53000. The port on this machine; prod has none.
- `CHATWOOT_MAILPIT_PORT`: Dev: empty for 58025. Where Mailpit shows the emails Chatwoot sent; prod has no
  Mailpit.
- `CHATWOOT_FRONTEND_URL`: Dev: empty for `http://desk.<stack>.localhost:53000`, but
  `just erpnext front-door-setup` reads it, so set it to that value before you run that recipe on dev.
  Required in prod: `https://desk.<domain>`.
- `CHATWOOT_FORCE_SSL`: Dev: empty for false. Prod: the tunnel ends TLS, so false is right there too.

### Rails core

- `CHATWOOT_SECRET_KEY_BASE`: Generated.
- `CHATWOOT_REDIS_URL`: Default in dev and prod: `redis://redis:6379`. The password is
  `CHATWOOT_REDIS_PASSWORD`.
- `CHATWOOT_REDIS_PASSWORD`: Generated.
- `CHATWOOT_DATABASE_URL`: Generated in prod. Chatwoot's role, password and database on the shared server in
  `postgres/`. Dev: empty for `postgres://chatwoot:chatwoot@postgres:5432/chatwoot`.
- `CHATWOOT_ENABLE_ACCOUNT_SIGNUP`, `CHATWOOT_SAFE_FETCH_ALLOW_PRIVATE_NETWORK`: Default in dev and prod: false.
- `CHATWOOT_RAILS_LOG_TO_STDOUT`: Default in dev and prod: true.
- `CHATWOOT_LOG_LEVEL`: Default in dev and prod: info.

### Front-door sign-in

Read by Hub Core's `hub_glue.rb` (the Chatwoot image files).

- `CHATWOOT_HUB_ORIGIN`: The origin of the site that frames Chatwoot: the ERP. Dev: empty for
  `http://erp.<stack>.localhost:53002`. Required in prod: `https://hub.<domain>`.
- `CHATWOOT_HUB_LOGIN_URL`: Where a visitor with no Chatwoot session goes: the hub program's `/desk/open`
  (its desk feature), which signs them in through the ERP and opens Chatwoot. Required in prod:
  `<OPENWEBUI_DESK_PUBLIC_URL>/desk/open`, such as `https://desk.<domain>/desk/open`. Dev: empty for
  `http://localhost:8800/desk/open`, the program's public port when it runs on this machine; the hub-agents
  container has no port here, so sign in with `/app/login?local=1` instead.
- `CHATWOOT_LOGOUT_REDIRECT_LINK`: Where Chatwoot sends a visitor after sign-out: the ERP's desk. Dev: empty
  for `http://erp.<stack>.localhost:53002/desk`. Required in prod: `https://hub.<domain>/desk`.

### Email

Dev: leave them empty to use Mailpit (mailpit, 1025, localhost, no STARTTLS). Any SMTP provider will do.

- `CHATWOOT_MAILER_SENDER_EMAIL`: Dev: empty for `<stack> <support@localhost>`. Required in prod, such as
  `Acme <support@<domain>>`.
- `CHATWOOT_SMTP_ADDRESS`, `CHATWOOT_SMTP_PORT`, `CHATWOOT_SMTP_DOMAIN`, `CHATWOOT_SMTP_ENABLE_STARTTLS_AUTO`:
  Required in prod: the host, port, domain, and STARTTLS (true or false).
- `CHATWOOT_SMTP_USERNAME`: Prod, when the server needs a login.
- `CHATWOOT_SMTP_PASSWORD`: You fill. Prod: the password (or API key) of your SMTP provider's login.
- `CHATWOOT_SMTP_AUTHENTICATION`: The login method (plain or login), not a key.

### Uploads bucket

Dev keeps uploads on a local volume.

- `CHATWOOT_STORAGE_ENDPOINT`, `CHATWOOT_STORAGE_REGION`, `CHATWOOT_STORAGE_BUCKET_NAME`: Required in prod: the
  bucket's S3 endpoint (with https://), region, and name.
- `CHATWOOT_STORAGE_ACCESS_KEY_ID`: You fill. Prod: an application key with read and write on the one bucket.
- `CHATWOOT_STORAGE_SECRET_ACCESS_KEY`: You fill. Prod.

### Admin and setup tokens

- `CHATWOOT_ADMIN_TOKEN`: You fill. An administrator's access token (Profile settings > Access token), for
  `just chatwoot setup`.
