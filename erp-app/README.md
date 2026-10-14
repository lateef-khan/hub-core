# hub_sign_in

A small Frappe v16 app that lets the Hub sign a Person into a company's own ERP (Frappe or ERPNext) with one click, and sign them out again. Hub Core ships it as source, as it ships `desk-image/`. Hub Core does not build or run the ERP image: the company builds it and puts this app in.

It is the other half of `HubCore.ErpNext`: the two change together.

## What it adds

| Route | What it does |
| --- | --- |
| `GET /api/method/hub_sign_in.sign_in?note=<jwt>` | Checks the note, signs the user in, redirects to `/app`. No session is made unless the note is good. |
| `GET /hub/sign-out` | Ends the browser's session, then posts `{ type: "hub:signed-out", app: "erp" }` to the parent frame, aimed at `hub_origin` only (never `*`). |

### The note

An HS256 JWT signed with the secret the Hub and the site share. Claims: `sub` (the Frappe user name), `aud` = `"erp"`, `exp` (60 seconds after it is made), `jti` (random). The sign-in refuses a note when:

- the signature does not match, the algorithm is not HS256, or a claim is missing;
- `aud` is not `erp`, or `exp` is not in the future;
- its `jti` was used before (kept in Frappe's cache until `exp`; one use only);
- the user does not exist, is disabled, or is `Guest`.

A refused note answers `401` and says nothing about why; the reason goes to the `hub_sign_in` log.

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
```

- `hub_secret`: at least 32 random characters. The same value goes in the Hub's `ErpNext:HubSecret`. With no `hub_secret` the sign-in refuses every note.
- `hub_origin`: the Hub's origin, `scheme://host[:port]`, no path. Without a valid one the sign-out page still ends the session but sends no message (it will not post to `*`), and the Hub waits for its timeout.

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

## Tests

The note check and the origin check are plain Python and do not need Frappe. `login_as`, the redirect and the sign-out page need a running site and are proved live, not here.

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
