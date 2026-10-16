# Desk image files

Hub Core talks to a company's own Chatwoot (the Desk). The company builds that Chatwoot image
itself. These files go into its image. Copy them, then use `Dockerfile.example` as the model for
the `COPY` lines. Hub Core does not build or run the image.

| File | Needed? |
| --- | --- |
| `initializers/hub_public_contact_guard.rb` | **Required** |
| `initializers/hub_glue.rb` | Optional |

## The contact guard (required)

Chatwoot's public contact API is open to anyone who knows the inbox identifier, and the identifier
is public. Given a stranger's email or phone, Chatwoot attaches the caller to the stranger's
contact and answers with that contact's name, email, and phone. The guard makes the public contact
routes keep the name and drop the rest. Hub Core's widget sends only a `source_id` and sets phone
and email through the staff API, so it loses nothing.

If Chatwoot will not start and names `hub_public_contact_guard.rb`, Chatwoot changed the method
the guard patches. Fix the guard before you update the image.

## The Hub glue (optional)

`hub_glue.rb` lets a parent page hold Desk in a frame and signs people in through the Hub. The parent is the Hub's Launcher, or the company's ERP when the ERP is the front door (ADR 0009):

- A response that refuses framing, with no `Content-Security-Policy` of its own, gets
  `frame-ancestors 'self' <HUB_ORIGIN>`. A response that already has its own policy is left alone.
- A plain `GET /app/login` (no `sso_auth_token`, no `?local=1`) redirects to `HUB_LOGIN_URL`.
  `?local=1` still shows Chatwoot's own form, for a back-door admin.
- `GET /hub/sign-out` deletes the Chatwoot session and posts `{ type: "hub:signed-out", app: "desk" }`
  to `HUB_ORIGIN`. It is a plain `GET`, so any link to it signs the current Desk session out.

Both environment variables are required when the glue is in the image: `HUB_ORIGIN` (the origin of
the page that frames Desk, which is the ERP's origin when the ERP is the front door, for example
`https://erp.example.com`) and `HUB_LOGIN_URL` (where a signed-out Desk sends the visitor to sign in
again: `<server>/v1/hub/desk/open`, where `<server>` is the origin of the host that maps the Hub Core
routes, for example `https://chat.example.com`). That route makes the Person's Desk user on the first
visit and redirects to a one-time sign-in link. If either is missing, Chatwoot's web container does not start. Also set Chatwoot's own
`LOGOUT_REDIRECT_LINK` to the same address as `HUB_LOGIN_URL`.

## What the company creates in its Chatwoot

Hub Core finds these through the API. It does not create them.

- **Two API inboxes: Chat and Phone.** Hub Core posts into them. Keep each one's webhook URL
  empty and its out-of-office message empty. The Hub is told the Chat inbox's public identifier and
  numeric id (`Desk:InboxIdentifier`, `Desk:InboxId`) and the Phone inbox's numeric id
  (`Desk:PhoneInboxId`) in the Hub's own settings; they are not Chatwoot SDK options. Turn off
  auto-assignment on both, so a handed-off conversation stays unassigned for any member to take.
- **An agent bot**, connected to both inboxes, with no outgoing URL. A new conversation then starts
  `pending`, which is the AI's. Its access token is the `ApiAccessToken` of one Chatwoot client
  identity.
- Staff who should get a ring mention, or the conversation of a call they answer, must be
  administrators or members of the Phone inbox; staff who should take a chat must be members of the
  Chat inbox. The Hub adds the Desk users it makes to both, and at every start it adds each Desk user a
  Person holds through a ready Desk link to both, so staff linked before there were two inboxes join
  the Chat inbox too. Administrators and staff no Person holds are left alone: add them by hand.
- No label and no custom attribute are needed. A team whose name is a phone department's key (for
  example `sales`) is set on a conversation the AI transfers to that department; turn off the team's
  auto-assignment too.

## How the Hub reaches Chatwoot

`Chatwoot:BaseUrl` and `Chatwoot:AccountId` are shared. Each Chatwoot identity is one keyed client
(`AddChatwootClient(serviceKey, ...)`) whose token lives in its own section and nowhere else; a token
in the shared `Chatwoot` section belongs to no identity.

| Identity | Setting | What the Hub does as it |
|---|---|---|
| Agent bot | `Chatwoot:Bot:ApiAccessToken` | posts the Agent's lines and notes, hands a chat to staff |
| Service user (an agent in the inbox) | `Chatwoot:Service:ApiAccessToken` | reads teams, contacts and their conversations |
| Administrator | `Chatwoot:Admin:ApiAccessToken` | reads who is in the account, adds Desk users to the inbox (Launcher) |
| Platform App | `Chatwoot:Platform:PlatformToken` | makes Desk users, puts them in the account, asks for their sign-in links and, to turn on their handoff alerts, their access tokens (Launcher) |

The `PlatformToken` is set per identity section, like the other tokens: only `Chatwoot:Platform`
holds it, and that identity needs no `ApiAccessToken`. A missing token stops the Hub at startup with
a message naming its setting, such as `Chatwoot:Platform:PlatformToken is required.`
