# hub_sign_in

A small Frappe v16 app that lets the Hub sign a Person into the apps of a company's own Frappe site (ERPNext, Frappe CRM, ...) with one click each, and sign them out again. Hub Core ships it as source, as it ships `desk-image/`. Hub Core does not build or run the ERP image: the company builds it and puts this app in.

It is the other half of `HubCore.Frappe`: the two change together.

## What it adds

The site lists the apps the Hub may sign in to in `hub_apps`: a map of app id to landing path, such as
`{"erp": "/desk", "crm": "/crm"}`. The app id is the Launcher tile's id.

| Route | What it does |
| --- | --- |
| `GET /api/method/hub_sign_in.sign_in?note=<jwt>` | Checks the note, signs the user in, redirects to the landing path of the note's app (`aud`). No session is made unless the note is good. |
| `GET /hub/sign-out` | Ends the browser's session, then posts `{ type: "hub:signed-out", app }` to the parent frame, once for each app in `hub_apps`, aimed at `hub_origin` only (never `*`). |
| `GET /login`, signed out | Redirects (`302`) to `hub_login_url` with `app=<id>` in its query: the app `redirect-to` points into (`/login?redirect-to=/crm` is `crm`), else `hub_default_app`, else `erp`. `GET /login?local=1` still shows the site's own form, for the back-door admin. |
| `GET <landing path>` or below, signed out | The same `302` to `hub_login_url` with that app's id: `/crm` and `/crm/leads` are `crm`, `/desk` is `erp`. |

With no valid `hub_login_url` the site keeps its own form and its own pages.

### Signed out in the Hub's frame

The Launcher frames each app at its landing path. The Hub signs a Person in only when a frame asks it
to, so a signed-out frame must end up on the Hub's sign-in page with `?app=<id>`:

1. A guest opens `/desk` or `/crm`. This app sends the request straight to `hub_login_url?app=erp`
   or `?app=crm`. (Frappe sends a guest on `/desk` to `/login`, and on `/crm` it draws a "not
   permitted" page with a Login button instead of redirecting, so the app answers both itself.)
   Frappe CRM's own script sends a user whose session ends to `/login?redirect-to=/crm`, which
   also ends at `?app=crm`.
2. The Hub's sign-in page, framed and with the Person signed in to the Hub, posts
   `{ type: "hub:needs-sign-in", app: "<id>" }` to the Hub page.
3. The Launcher asks the Hub for a one-time link for that app and loads it in the frame: the note
   signs the user in here and redirects to that app's landing path.

A refused note redirects to the same `hub_login_url?app=<id>`, where `<id>` is the app the note
names if the site lists it (read without trusting the signature, only to choose where to send the
visitor), else the default app. The frame then asks again, and the Launcher's loop guard turns a
second ask soon after into its "could not sign in" view, so a bad note never loops and never shows
raw JSON. Without a valid `hub_login_url` a refused note answers `401`.

A bare `/login` (no `redirect-to`) is for the default app. That is a choice: it is the page a
signed-out visitor reaches when nothing says which app they wanted, and the ERP is the one app
every site has. `hub_default_app` changes it, for a site where most visitors want another app.

### Signing out

The Launcher loads `/hub/sign-out` in the frame of every app it has opened, at the same path for each,
and waits for a `hub:signed-out` whose `app` is that tile's id. The page cannot tell which app's frame
it is in, so it posts one message for each app in `hub_apps`. One browser session serves every app on
the site, so ending it once ends it for all of them; a message for an app the Launcher has no tile for,
or has not opened, is ignored.

### The note

An HS256 JWT signed with the secret the Hub and the site share. Claims: `sub` (the Frappe user name), `aud` (the id of the app it signs in to, such as `"erp"` or `"crm"`), `exp` (60 seconds after it is made), `jti` (random). The sign-in refuses a note when:

- the signature does not match, the algorithm is not HS256, or a claim is missing;
- `aud` is not a key of `hub_apps`, or `exp` is not in the future;
- its `jti` was used before (kept in Frappe's cache until `exp`; one use only);
- the user does not exist, is disabled, or is `Guest`.

It also refuses a note that lasts more than 120 seconds, a note more than 5 seconds past its `exp` (the leeway for clock drift between the Hub and the site), an `aud` that is not exactly one string (a list is refused even if it names listed apps), and a `hub_secret` shorter than 32 bytes. `Administrator` is refused like `Guest`: it signs in on the site's own form.

A refused note says nothing about why; the reason goes to the `hub_sign_in` log. It redirects to `hub_login_url` (see below), or answers `401` when that is not set.

### Known limits

- **No 2FA.** The Hub is the sign-in, so this route skips Frappe's own two-factor step and password policy for the user it signs in. Frappe's IP restriction and login-hours rules still apply.
- **A note link works in any browser.** Nothing ties a note to the browser it was made for. Someone who copies their own note link and gets another person to open it within its 60 seconds signs that person in as the note's user (login CSRF) and replaces any session they had. The window is short and a note works once. This is accepted and known.
- **Clock drift.** Keep the Hub and the site on NTP. A site clock more than 5 seconds ahead of the Hub's refuses good notes.

## Install

Pick one.

**In `apps.json`** (the usual way to build a Frappe image) once this folder is in a git repo the build can reach:

```json
{ "url": "https://example.com/your/repo.git", "branch": "main" }
```

Frappe expects the repo root to be the app (it holds `pyproject.toml` and the `hub_sign_in/` package), so keep `erp-app/` as its own repo or subtree.

**A copy in the image.** Copy this folder to `apps/hub_sign_in` in the bench (a `COPY` line in the Dockerfile), then:

```sh
cd /home/frappe/frappe-bench
./env/bin/pip install -e apps/hub_sign_in
echo hub_sign_in >> sites/apps.txt    # only if the image build does not do it
bench --site <site> install-app hub_sign_in
```

Neither route needs a build step: the app has no JavaScript or doctypes.

## Configure the site

```sh
bench --site <site> set-config hub_secret '<value>'
bench --site <site> set-config hub_origin 'https://hub.example.com'
bench --site <site> set-config hub_login_url 'https://hub.example.com/chat/login.html'
bench --site <site> set-config hub_apps '{"erp": "/desk", "crm": "/crm"}'
bench --site <site> set-config hub_default_app 'erp'
```

- `hub_secret`: at least 32 random bytes, such as `openssl rand -hex 32` (the site refuses a shorter one). The same value goes in the Hub's `Frappe:HubSecret`. With no `hub_secret` the sign-in refuses every note.
- `hub_origin`: the Hub's origin, `scheme://host[:port]`, no path. Without a valid one the sign-out page still ends the session but sends no message (it will not post to `*`), and the Hub waits for its timeout.
- `hub_apps`: the apps the Hub may sign in to, a JSON object of app id to landing path. An id is
  lowercase letters, digits and `-`, starting with a letter (the Launcher's rule). A path starts
  with a single `/`, is not `/` itself and has no query, fragment, host or backslash. An entry that
  breaks this is dropped; text that is not a JSON object lists no apps, and every note is then
  refused. Unset means `{"erp": "/desk"}`, what a site had before this setting. The Hub's plugs
  (`AddFrappeApp(id, name, path)`) use the same ids and paths.
- `hub_default_app`: the app a signed-out `/login` with no `redirect-to` is for. It must be a key of
  `hub_apps`; unset, or not listed, means `erp`.
- `hub_login_url`: the Hub's sign-in page, an absolute `http(s)` URL. The app sets `app=<id>` in its
  query (replacing any `app` there). Without it, or with a value that is not an absolute URL,
  signed-out visitors get the site's own form, which a user the Hub made cannot use: it has no
  password.

## The Hub's API user

`Frappe:ApiKey` and `Frappe:ApiSecret` belong to an ERP user the Hub calls as. It needs no
System Manager: give it one role of its own, without desk access, that may read, create and write
`User` (level 0 in Role Permissions Manager). That is enough to find, make, turn off and turn on
users, and an adopted user keeps its roles. For `Frappe:NewUserRoles`, the role also needs read
and write on `User` at level 1; without it the ERP makes the user with no roles and says nothing.
A role that may write `User` can change any user but `Administrator`, so treat the key like an
admin's.

The Hub marks each user it makes or adopts with a `hub` row in the user's Social Logins (user id =
the Frappe user name). Frappe CRM reads any row but `frappe` with a user id as "signs in through
single sign-on" and so does not send a user with no password to `/update-password`. The row's
provider is a plain text field: the site needs no Social Login Key named `hub`, and the row cannot
be used to sign in. The same role rights cover it (the row is level 0 of `User`).

## nginx: let the Hub frame the ERP

The stock image sends `X-Frame-Options: SAMEORIGIN` from `/etc/nginx/snippets/security_headers.conf`, which stops the Launcher framing the ERP. In the image, replace this line:

```
add_header X-Frame-Options "SAMEORIGIN" always;
```

with:

```
add_header Content-Security-Policy "frame-ancestors 'self' <HUB_ORIGIN>" always;
```

where `<HUB_ORIGIN>` is the same origin as `hub_origin`. Leave the other headers in the file as they are. The browser must also send the session cookie into the frame: the Hub and the ERP must share a registrable domain (the cookie is `SameSite=Lax`).

## Layout

The code in `hub_sign_in/` is grouped by feature, one folder for each:

| Folder | Feature |
| --- | --- |
| `note_sign_in/` | The sign-in route: `sign_in.py` (the whitelisted `sign_in`) and `note.py` (the note check). |
| `signed_out_redirect/` | Sending a signed-out visitor to the Hub: `send_to_hub.py` (the `before_request` hook), `hub_app_for_request.py` and `hub_login_location.py`. |
| `hub_apps/` | Reading the site's `hub_apps` and `hub_default_app`. |
| `origin/` | `normalize_origin.py`, the check on `hub_origin`. |
| `sign_out/` | `get_context.py`, the work of the sign-out page. |

Rules:

- A feature is a folder with an `__init__.py`. Its modules sit in it, named after the main function or class they hold.
- Tests go in the feature's `__tests__/` folder, next to the code they test. `__tests__/` has no `__init__.py`; pytest runs with `--import-mode=importlib`, so two features may use the same test file name.
- Types (a `NamedTuple`, a `Protocol`, an exception) go in the feature's `types/` folder, one type to a file. A feature with no types has no `types/` folder.
- File and folder names are `snake_case`, not `kebab-case`. Python cannot import a name with a `-` in it.
- Frappe fixes some paths, so they stay where Frappe looks for them: `hooks.py`, `modules.txt`, `patches.txt`, the inner `hub_sign_in/hub_sign_in/` module folder, and `www/`. A page in `www/` is a URL route, so `www/hub/sign-out.html` keeps its `kebab-case` name; its `sign_out.py` only re-exports `get_context` from `sign_out/`.
- `/api/method/hub_sign_in.sign_in` is a path the Hub calls, so `hub_sign_in/__init__.py` keeps a `sign_in` at that path and loads it from `note_sign_in/` on demand. A feature folder must not be named `sign_in`: the folder would hide that function.

## Tests

The tests live in each feature's `__tests__/` folder (see Layout). The note check, the origin check, the `hub_apps` parsing and the sign-in redirect rules (which app a signed-out request is for, `/crm` included) are plain Python and do not need Frappe. `login_as`, the redirects themselves and the sign-out page need a running site and are proved live, not here.

Local virtualenv (Python 3.14):

```sh
cd erp-app
python3 -m venv .venv
.venv/bin/pip install "PyJWT~=2.13.0" pytest
.venv/bin/python -m pytest
```

Or in a throwaway container, using the ERP image (which has Python 3.14 and PyJWT):

```sh
docker run --rm -v "$PWD/erp-app:/src:ro" -w /src --entrypoint sh <erp-image> -c \
  'export PYTHONDONTWRITEBYTECODE=1; /home/frappe/frappe-bench/env/bin/pip install -q --target /tmp/t pytest && PYTHONPATH=/tmp/t /home/frappe/frappe-bench/env/bin/python -m pytest -q -p no:cacheprovider'
```

These are pytest tests, not Frappe `bench run-tests` tests.
