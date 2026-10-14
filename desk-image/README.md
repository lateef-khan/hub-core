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

`hub_glue.rb` lets the Hub hold Desk in a frame and signs people in through the Hub:

- A response that refuses framing, with no `Content-Security-Policy` of its own, gets
  `frame-ancestors 'self' <HUB_ORIGIN>`. A response that already has its own policy is left alone.
- A plain `GET /app/login` (no `sso_auth_token`, no `?local=1`) redirects to `HUB_LOGIN_URL`.
  `?local=1` still shows Chatwoot's own form, for a back-door admin.
- `GET /hub/sign-out` deletes the Chatwoot session and posts `{ type: "hub:signed-out", app: "desk" }`
  to `HUB_ORIGIN`. It is a plain `GET`, so any link to it signs the current Desk session out.

Both environment variables are required when the glue is in the image: `HUB_ORIGIN` (the Hub's
origin, for example `https://hub.example.com`) and `HUB_LOGIN_URL` (the Hub's sign-in page for
Desk). If either is missing, Chatwoot's web container does not start. Also set Chatwoot's own
`LOGOUT_REDIRECT_LINK` to the same address as `HUB_LOGIN_URL`.

## What the company creates in its Chatwoot

Hub Core finds these through the API. It does not create them.

- **An API inbox.** Hub Core posts into it. Keep its webhook URL empty and its out-of-office
  message empty. The Hub is told its public identifier and numeric id in the Hub's own settings;
  they are not Chatwoot SDK options.
- **An agent bot**, connected to the inbox, with no outgoing URL. A new conversation then starts
  `pending`, which is the AI's. Its access token is the `ApiAccessToken` of one Chatwoot client
  identity.
- **For the call-back feature only:** a conversation label and a conversation custom attribute
  for the call-back phone. Both names are configurable; the defaults are `callback` and
  `callback_phone`. Chatwoot drops a value for an attribute it does not define.
- Staff who should get a ring or call-back mention must be administrators or members of the
  inbox.

## How the Hub reaches Chatwoot

`Chatwoot:BaseUrl` and `Chatwoot:AccountId` are shared. Each Chatwoot identity is one keyed client
(`AddChatwootClient(serviceKey, ...)`) whose token lives in its own section and nowhere else; a token
in the shared `Chatwoot` section belongs to no identity.

| Identity | Setting | What the Hub does as it |
|---|---|---|
| Agent bot | `Chatwoot:Bot:ApiAccessToken` | posts the Agent's lines and notes, hands a chat to staff |
| Service user (an agent in the inbox) | `Chatwoot:Service:ApiAccessToken` | reads teams, contacts and their conversations |
| Administrator | `Chatwoot:Admin:ApiAccessToken` | reads who is in the account, adds Desk users to the inbox (Launcher) |
| Platform App | `Chatwoot:Platform:PlatformToken` | makes Desk users, puts them in the account, asks for their sign-in links (Launcher) |

The `PlatformToken` is set per identity section, like the other tokens: only `Chatwoot:Platform`
holds it, and that identity needs no `ApiAccessToken`. A missing token stops the Hub at startup with
a message naming its setting, such as `Chatwoot:Platform:PlatformToken is required.`
