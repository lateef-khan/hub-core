# desk settings

`desk` signs staff in to Chatwoot with ERPNext. Chatwoot sends a signed-out person to
`GET /desk/open` (set `HUB_LOGIN_URL` to it); ERPNext sends them back to `GET /desk/callback`;
they land in Chatwoot with a one-time sign-in link. Both routes are on the public port.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_DESK_ERP_URL` | ERPNext's address (required) |
| `OPENWEBUI_DESK_ERP_PUBLIC_URL` | The address a browser reaches ERPNext at, when `OPENWEBUI_DESK_ERP_URL` is one only the containers can reach; the sign-in page the browser is sent to uses it. Blank means the same address |
| `OPENWEBUI_DESK_CLIENT_ID`, `OPENWEBUI_DESK_CLIENT_SECRET` | The ERPNext OAuth client staff sign in with: grant `Authorization Code`, scopes `all openid`, redirect `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ROLE` | The ERPNext role that gives access to Chatwoot, or several role names separated by commas; a user who holds any one of them may sign in, and the sweep checks the same list. Spaces around a name and empty items are ignored. A blank value, or one of only commas and spaces, turns `desk` off (required) |
| `OPENWEBUI_DESK_PUBLIC_URL` | Where staff reach this program from outside, such as `https://desk.example.com`; the redirect URI is `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ERP_API_KEY`, `OPENWEBUI_DESK_ERP_API_SECRET` | An ERPNext API user that may read `User`; the sweep uses it (required). A key or secret that cannot go in an HTTP header turns `desk` off, and the log names both settings |
| `OPENWEBUI_HUB_INBOX_FILE` | Shared name; the company's inbox file. New staff are put in every inbox it lists that Chatwoot has; the inboxes are looked up at the start and at each sweep ([inboxes](inboxes.md)) (required) |
| `OPENWEBUI_DESK_SWEEP_EVERY` | Minutes between two sweeps, `5` by default; the first runs at start |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to list the members and the inboxes and to put users in inboxes (required) |
| `CHATWOOT_PLATFORM_TOKEN` | Shared name; the Platform App's token, to make users, put them in the account and make sign-in links (required) |

A person who signs in is linked to the Chatwoot user with their email (made if there is none). The
link is two custom attributes on that user, `hub_erp_user` and `hub_desk_ready`; there is no
database. The sweep takes a linked user out of the account when their ERPNext user is
off, missing, or no longer holds the role. Members the program did not link are left alone.
