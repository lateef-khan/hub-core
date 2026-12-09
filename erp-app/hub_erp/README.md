# hub_erp

An app for version 16 of the framework, for a company whose ERP is the front door. Staff sign in to the ERP,
and the Hub signs them in through the ERP's own OAuth server. This app is the ERP's side of that:

- every ERP user gets a Person id, a UUID, which is the `sub` of the ID token the Hub reads;
- the ERP becomes the OpenID Connect issuer, with the Hub's OAuth Client;
- people sign in with an email link, at a short `/signin` address;
- the Hub gets an API user with one narrow role that reads and changes Users.

It also sets up the rest of the company's ERP site from code, so a new site needs no browser and a
second run changes nothing: the setup wizard, the brand, the framework's own links hidden, each user's modules
by role, first-name usernames, the S3 bucket, the app drawer and the external apps. The company app adds
its own setup steps to the same run.

It is the ERP's half of staff sign-in: the ERP is the OpenID Connect issuer, and this app gives every
ERP user a UUID Person id. The two halves change together, so they ship with the same Hub Core version.

Company values (the Hub's client id and name, the roles, the email account name, the Company, the
module map) come from the company's own framework app, through hook keys. Settings that are secret or
differ by environment (SMTP, S3, the brand) come from environment keys. The company keeps no copy of this app: its ERP image
copies it from a files-only image at build time.

## Install

Hub Core ships this app as a files-only image, `ghcr.io/lateef-khan/hub-erp:<version>`. The company's ERP image copies it in. Build with the version, then install the company app, which brings `hub_erp` with it:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> .
bench --site <site> install-app <company app>
```

The Dockerfile lines, the registry login and local development are in [Install it in the ERP image](../../docs/erp-app/install.md).

## Run

Each setup call is `bench --site <site> execute hub_erp.front_door.<module>.<function>`. See [Run the front door](../../docs/erp-app/run-the-front-door.md) and [Site setup](../../docs/erp-app/site-setup.md).

## Tests

The tests run with pytest alone: no bench, no site. `conftest.py` puts a mock in place of `frappe`,
and each test patches what it needs.

```sh
cd erp-app/hub_erp
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest
```

They prove the logic. They do not prove the framework accepts the values; for that, install the app on a
site. Format with tabs: `ruff format` and `ruff check` read `pyproject.toml`. CI runs the tests and
ruff, the JavaScript tests (`npm test` here, and `npm ci && npm test` in `frontend/` for Field Service and the Item Explorer grid and item picker), the finished good filter's browser
check (see [Finished good filter](../../docs/erp-app/shop/finished-good-filter/index.md)), and builds the framework UI kit pages (`npm run build`).
The release workflow builds the files image at each version tag and checks that it holds the app and nothing else.

## Layout

The rules for this layout (one folder per feature, `types/`, `__tests__/`) are in
[template/hub/conventions/python.md](../../template/hub/conventions/python.md), "Names and layout".

```
erp-app/
  Dockerfile                  the files image (ghcr.io/lateef-khan/hub-erp)
  hub_erp/                    the app (pyproject.toml, this README); its docs are in Hub Core's docs/erp-app/
    package.json  .npmrc      the Desk bundles' npm packages (TanStack) and the JavaScript tests (Vitest)
    frontend/                 the frappe-ui pages: one Vite project, a folder for each page in src/pages/, built by `npm run build` (see docs/erp-app/frappe-ui-pages/index.md)
    browser-check/            the shop finished good filter in headless Chrome, against Webshop's script (`npm run check:shop`), and the Ask AI chat's theme and layout (`npm run check:ask-ai`, docs/erp-app/ask-ai/index.md)
    conftest.py               puts a mock in place of frappe when it is not installed
    hub_erp/                  the Python package
      hooks.py  modules.txt  patches.txt  templates/
      public/                 the Desk scripts and the app drawer icons, served at /assets/hub_erp/
      hub_erp/                the one framework Module, "Hub ERP": every DocType, page and report of the app (the module's folder is its scrubbed name)
      <feature>/              front_door, hub_api, site_setup, branding, module_access, external_apps, purchasing, ...
        <thing>.py            the code
        types/<type_name>.py  the feature's types, one type per file
        __tests__/test_<thing>.py
```

## Docs

The docs are in Hub Core's top-level `docs/` folder. Start at [docs/erp-app/index.md](../../docs/erp-app/index.md):
one file for each topic, and `service/` for the service side.
