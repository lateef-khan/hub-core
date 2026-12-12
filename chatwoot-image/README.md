# Chatwoot image files

Hub Core talks to a company's own Chatwoot (the Desk). The company builds that Chatwoot image
itself, from the stock `chatwoot/chatwoot:<tag>-ce` image. Hub Core does not build or run
the image. It ships the files for it as a small files-only image on GitHub's image registry (GHCR),
`ghcr.io/lateef-khan/hub-chatwoot:<version>`, one tag for each release. The company's Dockerfile copies
the files out of it at build time. No copy of these files lives in the company's repository.
`Dockerfile.example` is the model.

| File in the image | Needed? |
| --- | --- |
| `initializers/hub_public_contact_guard.rb` | **Required** |
| `initializers/hub_glue.rb` | Optional |
| `bin/brand-icons` | Optional |

## The files image

`<version>` is the release tag without the leading `v`: tag `v0.3.0` makes `hub-chatwoot:0.3.0`. The
image is `FROM scratch`. It holds these three files and nothing else: no Chatwoot, no operating
system, nothing to run. It is not a base image. The company's Chatwoot still starts from stock
Chatwoot, and the build copies these files in. The layout is fixed:

```
/bin/brand-icons
/initializers/hub_glue.rb
/initializers/hub_public_contact_guard.rb
```

A later release may add files. The three above keep their paths, so a Dockerfile that copies them by
name keeps working. `chatwoot-image/Dockerfile` builds it; the release workflow builds it, checks its files and pushes
it at each version tag. CI on a pull request does not build it.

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
`../hub-core`. The example reads its `chatwoot-image` folder as a second build context instead of
pulling the image, and needs no login:

```sh
if [ -n "${HUB_CORE_LOCAL:-}" ]; then
  set -- --build-arg HUB_CHATWOOT_SOURCE=local --build-context hub-core=../hub-core/chatwoot-image
else
  set -- --build-arg HUB_CORE_VERSION=0.6.1
fi
docker build "$@" --build-context brand=./brand .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/chatwoot-image }` and `args: { HUB_CHATWOOT_SOURCE: local }` in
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

Before it pushes the files image, the release workflow builds `Dockerfile.example` against the test
logo in `chatwoot-image/test/brand/` and checks the result.

## The contact guard (required)

Chatwoot's public contact API is open to anyone who knows the inbox identifier, and the identifier
is public. Given a stranger's email or phone, Chatwoot attaches the caller to the stranger's
contact and answers with that contact's name, email, and phone. The guard makes the public contact
routes keep the name and drop the rest. Hub Core's widget sends only a `source_id` and sets phone
and email through the staff API, so it loses nothing.

If Chatwoot will not start and names `hub_public_contact_guard.rb`, Chatwoot changed the method
the guard patches. Fix the guard before you update the image.

## The Hub glue (optional)

`hub_glue.rb` lets a parent page hold Desk in a frame and signs people in through the Hub. The parent is the company's ERP, the front door:

- A response that refuses framing, with no `Content-Security-Policy` of its own, gets
  `frame-ancestors 'self' <HUB_ORIGIN>`. A response that already has its own policy is left alone.
- A plain `GET /app/login` (no `sso_auth_token`, no `?local=1`) redirects to `HUB_LOGIN_URL`.
  `?local=1` still shows Chatwoot's own form, for a back-door admin.
- `GET /hub/sign-out` deletes the Chatwoot session and posts `{ type: "hub:signed-out", app: "desk" }`
  to `HUB_ORIGIN`. It is a plain `GET`, so any link to it signs the current Desk session out.

Both environment variables are required when the glue is in the image: `HUB_ORIGIN` (the origin of
the page that frames Desk, which is the ERP's origin, for example
`https://erp.example.com`) and `HUB_LOGIN_URL` (where a signed-out Desk sends the visitor to sign in
again: `<OPENWEBUI_DESK_PUBLIC_URL>/desk/open`, the hub program's desk route, for example
`https://desk.example.com/desk/open`). That route makes the Person's Desk user on the first
visit and redirects to a one-time sign-in link. If either is missing, Chatwoot's web container does not start. Also set Chatwoot's own
`LOGOUT_REDIRECT_LINK` to the same address as `HUB_LOGIN_URL`.

## What the company sets up in its Chatwoot

The company lists its inboxes in one file, `chatwoot/inboxes.tsv`: each inbox's name, its channel, who
answers it, and for a Website inbox the site's address ([inboxes](../docs/rust/inboxes.md)). Hub Core's
starter file lists none, and a file that lists none gets none. Each Hub feature finds its inboxes in
Chatwoot by the names in that file, so no inbox id goes into any setting. A Hub feature needs something
in Chatwoot only when that feature is on. Each feature's settings are on its own page in
[docs/rust/](../docs/rust/index.md).

- **The chats** ([`chat`](../docs/rust/chat.md)) answer each inbox the file says `chat <model>` for,
  with that Open WebUI model, whatever the inbox's channel. An agent bot in the inbox posts to the
  program's `POST /chat/chatwoot` route on the private port. With a bot in the inbox, Chatwoot starts
  each new conversation `pending`. The chats answer only a `pending` conversation, so a conversation a
  person took over is left to them.
- **Phone** ([`phone`](../docs/rust/phone/index.md)) writes each call into the inbox the file says `phone`
  for. It finds or makes the caller's contact and conversation there.
- **Call log** ([`calls`](../docs/rust/calls.md)) copies ended calls into the same inbox.
- **Staff sign-in** ([`desk`](../docs/rust/desk.md)) puts each person it links into every inbox the
  file lists.

The kind and number of inboxes and who is in each inbox are the company's choice. Chatwoot shows a
member of staff who is not an administrator only the conversations of the inboxes they are in. Teams
and contact custom attributes are optional too: a transfer sets a team only when Chatwoot has one of
that name or id, and the chats save only the contact fields Chatwoot defines.

The ops kit's `just chatwoot setup` makes or updates the API and Website inboxes the file lists. A
channel that needs a sign-in with an outside service (WhatsApp, Facebook, email, ...) the company
connects once by hand in Chatwoot, with the name the file gives it; setup only checks that it is
there. Setup makes the agent bot for the features that are on and connects it to their inboxes.

## How the Hub reaches Chatwoot

Every feature that talks to Chatwoot reads `CHATWOOT_URL` and `CHATWOOT_ACCOUNT_ID`, and two of the
three tokens below. A feature whose token is not set stays off, and the log and `/health` name the
setting; the other features still start.

| Setting | Whose token | What the Hub does with it | Features |
|---|---|---|---|
| `CHATWOOT_ADMIN_TOKEN` | An administrator's access token | Reads conversations, contacts and teams; makes a caller's contact and conversation; saves contact fields; finds the member of staff behind a phone line; lists the account's members and inboxes, and puts users in inboxes | `chat`, `phone`, `calls`, `desk` |
| `CHATWOOT_BOT_TOKEN` | The agent bot's access token | Posts the answers, a call's lines and the notes; sets the team; opens a conversation or gives it to a member of staff. Chatwoot shows the bot as the sender | `chat`, `phone`, `calls` |
| `CHATWOOT_PLATFORM_TOKEN` | A Platform App's token | Makes Chatwoot users, puts them in the account, marks them linked, and asks for their sign-in links and, to turn on their hand-off alerts, their access tokens | `desk` |
