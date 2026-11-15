# Desk image files

Hub Core talks to a company's own Chatwoot (the Desk). The company builds that Chatwoot image
itself, from the stock `chatwoot/chatwoot:<tag>-ce` image (ADR 0006). Hub Core does not build or run
the image. It ships the files for it as a small files-only image on GitHub's image registry (GHCR),
`ghcr.io/lateef-khan/hub-desk:<version>`, one tag for each release. The company's Dockerfile copies
the files out of it at build time. No copy of these files lives in the company's repository.
`Dockerfile.example` is the model.

| File in the image | Needed? |
| --- | --- |
| `initializers/hub_public_contact_guard.rb` | **Required** |
| `initializers/hub_glue.rb` | Optional |
| `bin/brand-icons` | Optional |

## The files image

`<version>` is the release tag without the leading `v`: tag `v0.3.0` makes `hub-desk:0.3.0`. The
image is `FROM scratch`. It holds these three files and nothing else: no Chatwoot, no operating
system, nothing to run. It is not a base image. The company's Chatwoot still starts from stock
Chatwoot, and the build copies these files in. The layout is fixed:

```
/bin/brand-icons
/initializers/hub_glue.rb
/initializers/hub_public_contact_guard.rb
```

A later release may add files. The three above keep their paths, so a Dockerfile that copies them by
name keeps working. `desk-image/Dockerfile` builds it; the release workflow pushes it and CI builds
it on every pull request that changes `desk-image/`.

## Pulling it

Hub Core is private, so the registry needs a login. Use a classic personal access token with
`read:packages`. It is the same token that reads the `hub-erp` image, so one token
reads everything:

```sh
echo "$HUB_CORE_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
docker build --build-arg HUB_CORE_VERSION=0.6.1 --build-context brand=./brand .
```

In GitHub Actions, log in with that token kept as a repository secret (`docker/login-action` with
`registry: ghcr.io`), before the build step.

`Dockerfile.example` names the image in its first `FROM`, with `HUB_CORE_VERSION` as the tag. Change
`HUB_CORE_VERSION` to take a newer release. Then it copies the files into the stock Chatwoot image.
The image's history holds only the paths and the version, never the token.

## Local development

To try a change to these files before there is a release, build from a checkout of Hub Core at
`../hub-core`. The example reads its `desk-image` folder as a second build context instead of
pulling the image, and needs no login:

```sh
if [ -n "${HUB_CORE_LOCAL:-}" ]; then
  set -- --build-arg HUB_DESK_SOURCE=local --build-context hub-core=../hub-core/desk-image
else
  set -- --build-arg HUB_CORE_VERSION=0.6.1
fi
docker build "$@" --build-context brand=./brand .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/desk-image }` and `args: { HUB_DESK_SOURCE: local }` in
an override file that only local development uses, because Compose fails on a context path that does
not exist.

## The brand icons (optional)

Chatwoot has no setting for its browser tab icon. `bin/brand-icons <brand-folder>` makes the icons
from the company logo with the ImageMagick that the Chatwoot image ships. The brand folder holds:

- `brand.env`, with a line `BRAND_LOGO_FILE=<name>`.
- `logos/<name>`, a PNG. Use one at least 192x192; a smaller logo is scaled up and looks soft.

It writes these files to `/app/public`:

| Files | What they are |
| --- | --- |
| `favicon-16x16.png`, `favicon-32x32.png`, `favicon-96x96.png`, `android-icon-192x192.png` | The tab icons Chatwoot links |
| `favicon-badge-16x16.png`, `favicon-badge-32x32.png`, `favicon-badge-96x96.png` | The same logo with a red dot, for the unread badge |

The home-screen and tile icons (`apple-icon-*`, `ms-icon-*`, the other `android-icon-*` sizes) stay
Chatwoot's, to match the Chatwoot name in its `manifest.json`. A missing `BRAND_LOGO_FILE`, or a
logo that is not in `logos/`, stops the script with a message, so the build fails.

CI builds `Dockerfile.example` against the test logo in `desk-image/test/brand/` and checks the
result.

## The contact guard (required)

Chatwoot's public contact API is open to anyone who knows the inbox identifier, and the identifier
is public. Given a stranger's email or phone, Chatwoot attaches the caller to the stranger's
contact and answers with that contact's name, email, and phone. The guard makes the public contact
routes keep the name and drop the rest. Hub Core's widget sends only a `source_id` and sets phone
and email through the staff API, so it loses nothing.

If Chatwoot will not start and names `hub_public_contact_guard.rb`, Chatwoot changed the method
the guard patches. Fix the guard before you update the image.

## The Hub glue (optional)

`hub_glue.rb` lets a parent page hold Desk in a frame and signs people in through the Hub. The parent is the company's ERP, the front door (ADR 0009):

- A response that refuses framing, with no `Content-Security-Policy` of its own, gets
  `frame-ancestors 'self' <HUB_ORIGIN>`. A response that already has its own policy is left alone.
- A plain `GET /app/login` (no `sso_auth_token`, no `?local=1`) redirects to `HUB_LOGIN_URL`.
  `?local=1` still shows Chatwoot's own form, for a back-door admin.
- `GET /hub/sign-out` deletes the Chatwoot session and posts `{ type: "hub:signed-out", app: "desk" }`
  to `HUB_ORIGIN`. It is a plain `GET`, so any link to it signs the current Desk session out.

Both environment variables are required when the glue is in the image: `HUB_ORIGIN` (the origin of
the page that frames Desk, which is the ERP's origin, for example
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
  example `sales`) is set on a conversation the AI transfers to that department's extension; turn off the team's
  auto-assignment too.

## How the Hub reaches Chatwoot

`Chatwoot:BaseUrl` and `Chatwoot:AccountId` are shared. Each Chatwoot identity is one keyed client
(`AddChatwootClient(serviceKey, ...)`) whose token lives in its own section and nowhere else; a token
in the shared `Chatwoot` section belongs to no identity.

| Identity | Setting | What the Hub does as it |
|---|---|---|
| Agent bot | `Chatwoot:Bot:ApiAccessToken` | posts the Agent's lines and notes, hands a chat to staff |
| Service user (an agent in the inbox) | `Chatwoot:Service:ApiAccessToken` | reads teams, contacts and their conversations |
| Administrator | `Chatwoot:Admin:ApiAccessToken` | reads who is in the account, adds Desk users to the inbox (Desk linking) |
| Platform App | `Chatwoot:Platform:PlatformToken` | makes Desk users, puts them in the account, asks for their sign-in links and, to turn on their handoff alerts, their access tokens (Desk linking) |

The `PlatformToken` is set per identity section, like the other tokens: only `Chatwoot:Platform`
holds it, and that identity needs no `ApiAccessToken`. A missing token stops the Hub at startup with
a message naming its setting, such as `Chatwoot:Platform:PlatformToken is required.`
