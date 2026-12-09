# Secrets: the ERP

The keys of the `erpnext` app. Labels are in [index.md](index.md). `just erpnext` strips the `ERPNEXT_`
prefix. The bucket keys are not container settings: `just erpnext setup` writes them into the site, so run it
again after you change one.

## AI agents' keys

`just erpnext setup` writes one line per AI agent that lists the erp server in `open-webui/agents.yaml`
(`agent_headers`), in quotes: `ERPNEXT_AGENT_AUTH_<AGENT>="token <key>:<secret>"`, the agent id in upper case
with `-` as `_`. It is the key of that agent's own ERP user `hub-ai-<agent>@erp.invalid` (role `Hub AI <agent>`).
Setup owns these lines: it takes out the line of an agent no longer in `agents.yaml`, and
`just erpnext agent-key-rotate <env> <agent>` gives one agent a new key. Do not edit them by hand.

## The ERP's Alloy

- `ERPNEXT_OTEL_RECEIVER`: Optional. true runs the ERP app's own Alloy, which takes the stack's own programs'
  traces at `http://erp-otlp:4318` and hands them to the ERP's Traces page
  ([docs/erp-app/traces-outside.md](../erp-app/traces-outside.md)). Empty: off, and setup turns the trace sender
  off.
- `ERPNEXT_OTEL_AUTH`: Set by `just erpnext setup` while the Alloy is on, in quotes: `"token <key>:<secret>"`, the
  key of the trace sender `hub-traces@erp.invalid`. Alloy sends it to the ERP. Do not edit it by hand.

## Address and ports

- `ERPNEXT_HOST_PORT`: Dev: empty for 53002. The port on this machine; prod has none.
- `ERPNEXT_HOST_NAME`: Prod: the ERP's public origin, `https://hub.<domain>`. Dev:
  `http://erp.<stack>.localhost:53002` (the same origin as `CHATWOOT_HUB_ORIGIN`). Setup does not read it.
  `just erpnext front-door-setup` gives it to `hub_erp.front_door.setup.apply` as `erp_url`, which writes it
  as the site's `host_name` (its URL in emails and links) and as the issuer of the Hub's sign-in.
- `ERPNEXT_HUB_URL`: The Hub's public origin: the host of Open WebUI (`OPENWEBUI_PUBLIC_URL`), where the tunnel
  also sends `/desk/*`, `/phone/*` and `/calls/*` to the hub program, such as `https://chat.<domain>`. Required
  for `just erpnext front-door-setup`, which gives it to `hub_erp.front_door.setup.apply` as `hub_url`: the
  address of the ERP's app tiles, of the hub program's sign-out page (`/desk/sign-out-chat`) that the ERP loads
  when a user signs out, and of the OAuth Client below. Dev: `http://localhost:3080`, Open WebUI's address.
- `ERPNEXT_HUB_CLIENT_SECRET`: Generated. The secret of the ERP OAuth Client that the company app's
  `hub_erp_client_id` names. `just erpnext front-door-setup` makes that client at `ERPNEXT_HUB_URL` with this
  value. `just erpnext` leaves it out of the ERP's containers.

## Database and site

- `ERPNEXT_DB_ROOT_PASSWORD`: Generated. The MariaDB root password. Read only when the database volume starts
  empty.
- `ERPNEXT_ADMIN_PASSWORD`: Generated. The password of the user Administrator. Read only when
  `just erpnext setup` makes the site; change it in the ERP after that.
- `ERPNEXT_ENCRYPTION_KEY`: Generated. The site's key for every saved password (the bucket key, email
  passwords). Never change it: a new key cannot read what the old one saved.
- `ERPNEXT_DB_BUFFER_POOL_SIZE`: Optional. The database's memory cache, such as `2G`. Empty for `1G`. Give it
  about the size of the database, and leave the host room for everything else. It takes effect when the
  database restarts.

## Outgoing email (the sign-in link)

Email-link sign-in mails a one-time link, so prod needs all five. `just erpnext setup` makes the ERP's one
outgoing Email Account from them; the framework logs in to the server when it saves, so a wrong value stops
setup. Any SMTP provider will do. Dev: leave `ERPNEXT_SMTP_HOST` empty for no Email Account (dev sends no mail).

- `ERPNEXT_SMTP_HOST`: You fill. Your SMTP provider's server, such as `smtp.example.com`.
- `ERPNEXT_SMTP_PORT`: You fill. 465 starts TLS at once; any other port, such as 587, upgrades with STARTTLS.
- `ERPNEXT_SMTP_USER`: You fill. The login your SMTP provider gave you.
- `ERPNEXT_SMTP_PASSWORD`: You fill. Its password (or API key).
- `ERPNEXT_SMTP_SENDER`: You fill. The From address, on a domain verified in the provider (SPF, DKIM), such as
  `erp@<domain>`.

## Files and backups (S3)

Optional in dev, where files then stay on the sites volume. In prod, without them, files and backups stay on
the server only. A bucket for the ERP only, and a key with read and write on it.

- `ERPNEXT_S3_ENDPOINT_URL`: You fill. Such as `https://<account>.r2.cloudflarestorage.com`.
- `ERPNEXT_S3_REGION`: You fill. `auto` for Cloudflare R2.
- `ERPNEXT_S3_BUCKET`, `ERPNEXT_S3_ACCESS_KEY_ID`, `ERPNEXT_S3_SECRET_ACCESS_KEY`: You fill.
- `ERPNEXT_S3_BACKUP_RETENTION_DAYS`: Optional. How many days the bucket keeps a daily backup. Empty: 30.
- `ERPNEXT_S3_BACKUP_CRON`: Optional. When the daily backup runs, as a cron line in site time. Empty:
  `0 2 * * *` (02:00).
