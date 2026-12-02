# Run the front door

Each function is `bench --site <site> execute hub_erp.front_door.<module>.<function>`. A failure prints
its message and exits with status 1. Progress goes to stderr.

| Function | Arguments | Does |
| --- | --- | --- |
| `setup.apply` | `erp_url`, `client_secret`, `hub_url`, `desk_url=None`, `open_webui_url=None`, `open_webui_client_secret=None`, `desk_client_secret=None`, `desk_program_url=None` | Always: makes the roles of `hub_erp_roles`; gives a new UUID to each user whose `frappe` row is not a UUID; sets the Social Login Key `frappe` (its `base_url` is the issuer; the key stays off); writes `host_name` = `erp_url`; makes the OAuth Client `hub_erp_client_id` (redirect `<hub_url>/signin-erp`, allowed roles `hub_erp_roles`, no Allow/Deny screen) and writes the site config keys `hub_url` and `desk_url`. `client_secret` is `ERPNEXT_HUB_CLIENT_SECRET` in the ops kit's `secrets/<env>.env`, at least 32 characters, because it signs the ID token. With `open_webui_url` (needs `open_webui_client_secret`) makes the OAuth Client `open-webui` (redirect `<open_webui_url>/oauth/oidc/callback`), and `desk_program_url` (needs `desk_client_secret`) makes the OAuth Client `desk` (redirect `<desk_program_url>/desk/callback`, the address the desk program sends; `desk_url` stays Chatwoot's origin for the site config). Both: Authorization Code, scopes `all openid`, no Allow/Deny screen, allowed roles `hub_erp_roles`, secret at least 32 characters. A second run finds each by name and updates it, so there is one of each |
| `email.apply_email` | none (reads the environment) | The one outgoing Email Account, `hub_erp_email_account`, set as the default outgoing account. System Settings: email-link sign-in on, the link good for 10 minutes, 30 asks an hour. The framework logs in to the SMTP server when it saves the account. Port 465 uses SSL; any other port uses STARTTLS. Password sign-in stays on |
| `passwords.lock_passwords` | none | Turns password sign-in off, the Administrator's too. Refused while email-link sign-in is off. The break-glass is `bench --site <site> browse --user Administrator` |
| `passwords.unlock_passwords` | none | Turns password sign-in on again |

Run `apply` with `erp_url`, `client_secret`, `hub_url` and `desk_url`. When the ERP moves to another
host, run `apply` again with the new `erp_url`.

The Hub's API user is not a function of its own. Site setup (`site_setup.run.run`, step 9) makes it,
and prints a new key pair on stdout as `HUB_API_PAIR <key> <secret>`, for the setup script to write
into the Hub's settings (`OPENWEBUI_DESK_ERP_API_KEY`, `OPENWEBUI_DESK_ERP_API_SECRET`). With the known pair in
`HUB_API_KEY` and `HUB_API_SECRET` still the user's, it keeps it and prints nothing.

The role `Hub User Manager` has no desk access. It may read, create and change User at permission
level 0, and read User at level 1, because the User roles table is a level 1 field. Each run sets those
rights again. It keeps a permission row that is already there, made by hand or by an earlier run, and
makes only a missing one. It deletes a row of the role on any other DocType or level.
