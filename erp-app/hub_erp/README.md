# hub_erp

A Frappe v16 app for a company whose ERPNext is the front door (ADR 0009). Staff sign in to the ERP,
and the Hub signs them in through the ERP's own OAuth server. This app is the ERP's side of that:

- every ERP user gets a Person id, a UUID, which is the `sub` of the ID token the Hub reads;
- the ERP becomes the OpenID Connect issuer, with the Hub's OAuth Client;
- people sign in with an email link, at a short `/signin` address;
- the Hub gets an API user with one narrow role that reads and changes Users.

It is the other half of the Hub's `AddErpSignIn` and `ErpUsers`. Hub Core's ERP sign-in refuses an ID
token whose `sub` is not a UUID, and only this app makes it one. The two halves change together, so
they ship with the same Hub Core version.

Company values (the Hub's client id and name, the roles, the email account name) come from the
company's own Frappe app, through hook keys. The company keeps no copy of this app: its ERPNext image
copies it from a files-only image at build time.

## What it adds

| Folder | Does |
| --- | --- |
| `front_door/person_id.py` | Gives every user a UUID Person id in their `frappe` Social Logins row (`doc_events`, User `before_validate`) |
| `front_door/setup.py` | `apply`: the roles, a UUID for each user that lacks one, the issuer, `host_name`; with `hub_url`, the OAuth Client and the site config keys `hub_url` and `desk_url` |
| `front_door/email.py` | `apply_email`: the one outgoing Email Account and email-link sign-in |
| `front_door/sign_in_link.py` | The email-link email carries `<site>/signin?key=...`. `templates/emails/login_with_email_link.html` and a `website_redirects` rule in `hooks.py` send `/signin` to Frappe's `login_via_key` |
| `front_door/passwords.py` | `lock_passwords` / `unlock_passwords`: password sign-in off / on |
| `hub_api/` | The Hub's API user `hub-api@erp.invalid` and its role `Hub User Manager` |
| `site_defaults/site_defaults.py` | `apply_site_defaults`, on every install and migrate: System Settings `disable_system_update_notification` on; with Frappe CRM installed, CRM's standard "About" menu item hidden |
| `shared/` | `ensure_document`, `entry_point` (for `bench execute`), the environment reader and the hook reader |

Everything it changes in ERPNext is made by its code, never by hand, and a second run changes nothing.

## The company app's hooks

The company's own Frappe app sets these keys in its `hooks.py`. It also names `hub_erp` as a
required app, so `bench install-app <company app>` installs `hub_erp` first:

```python
required_apps = ["hub_erp"]

hub_erp_roles = ["Acme-Admin", "Acme-Staff", "Support Team"]
hub_erp_client_id = "acme-hub"
hub_erp_client_name = "Acme AI"
hub_erp_email_account = "Acme Outgoing"
```

| Key | Kind | Used by | What it is |
| --- | --- | --- | --- |
| `hub_erp_roles` | list | `setup.apply` | The roles that may sign in to the Hub: the OAuth Client's allowed roles. `apply` makes each one the site lacks, with desk access. A role that is there, such as ERPNext's own `Support Team`, is left as it is |
| `hub_erp_client_id` | one value | `setup.apply` with `hub_url` | The OAuth Client's name. It is the Hub's `Auth:Erp:ClientId` |
| `hub_erp_client_name` | one value | `setup.apply` with `hub_url` | The OAuth Client's app name: the Hub's name |
| `hub_erp_email_account` | one value | `email.apply_email` with an SMTP host | The name of the outgoing Email Account |

Frappe gathers a hook key from every installed app, in install order. For a list key, this app takes
the values of every app together, each once. For a one-value key, the last installed app wins, which
is the company app. A function that needs a key that no app sets stops with
`Set <key> in the company app's hooks.py.`, before it changes anything.

Frappe's own hooks follow Frappe's rules:

- **`doc_events` all run.** This app's User `before_validate` gives the Person id. The company app may
  add its own handlers for User; both run.
- **Templates: the last installed app wins.** This app's `templates/emails/login_with_email_link.html`
  replaces Frappe's. A company app that ships the same path replaces this app's. After a Frappe
  upgrade, compare it with Frappe's.
- **`override_whitelisted_methods` has one winner,** the app that loads last. This app overrides no
  method today. When a later Hub Core version does, and the company app overrides the same method,
  only the company app's function runs: it must call this app's function itself.

## Site defaults

`hooks.py` runs `site_defaults.apply_site_defaults` as `after_install` and `after_migrate`, so there is
no step to run by hand. It changes two things, and a second run saves nothing:

- **No update pop-up.** System Settings `disable_system_update_notification` is set to on. Frappe
  then shows no "New updates are available" pop-up to System Managers
  (`frappe.utils.change_log.check_for_update`, the scheduler job). Only that one field is written,
  so this works on a new site before the setup wizard, when `language` and `time_zone` are still empty.
- **No "About" in CRM's menu.** Only when the `crm` app is installed: in FCRM Settings, the
  `dropdown_items` row with `name1` = `about` and `is_standard` set (CRM v1.87.0, `crm/hooks.py`
  `standard_dropdown_items`) gets its `hidden` box checked. Other rows are left as they are. With no
  CRM, or no such row, it does nothing and raises no error. CRM's own migrate keeps the box as set.
  When CRM is installed after hub_erp, the box is set on the next `bench migrate`.

A company that wants the pop-up, or CRM's "About", must not install hub_erp, or must undo the setting in
its own app after hub_erp's `after_migrate` (its hook runs later, since the company app installs after
hub_erp).

## Run it

Each function is `bench --site <site> execute hub_erp.front_door.<module>.<function>`. A failure prints
its message and exits with status 1. Progress goes to stderr.

| Function | Arguments | Does |
| --- | --- | --- |
| `setup.apply` | `erp_url`, `client_secret`, `hub_url=None`, `desk_url=None` | Always: makes the roles of `hub_erp_roles`; gives a new UUID to each user whose `frappe` row is not a UUID; sets the Social Login Key `frappe` (its `base_url` is the issuer; the key stays off); writes `host_name` = `erp_url`. Only with `hub_url`: the OAuth Client `hub_erp_client_id` (redirect `<hub_url>/signin-erp`, allowed roles `hub_erp_roles`, no Allow/Deny screen) and the site config keys `hub_url` and `desk_url`. `client_secret` is the Hub's `Auth:Erp:ClientSecret`, at least 32 characters, because it signs the ID token |
| `email.apply_email` | none (reads the environment) | The one outgoing Email Account, `hub_erp_email_account`, set as the default outgoing account. System Settings: email-link sign-in on, the link good for 10 minutes, 30 asks an hour. Frappe logs in to the SMTP server when it saves the account. Port 465 uses SSL; any other port uses STARTTLS. Password sign-in stays on |
| `passwords.lock_passwords` | none | Turns password sign-in off, the Administrator's too. Refused while email-link sign-in is off. The break-glass is `bench --site <site> browse --user Administrator` |
| `passwords.unlock_passwords` | none | Turns password sign-in on again |

Run `apply` in two stages, so nothing points at the Hub before it is live. First with `erp_url` and
`client_secret` only. Then, when the Hub is live, again with `hub_url` and `desk_url`. When the ERP
moves to another host, run `apply` again with the new `erp_url`.

The Hub's API user is not a `bench execute` function. The company's site setup calls it, and writes
a new key pair it returns into the Hub's settings (`Auth:Erp:ApiKey`, `Auth:Erp:ApiSecret`):

```python
from hub_erp.hub_api.hub_api_user import ensure_hub_api_user, load_known_pair

pair = ensure_hub_api_user(load_known_pair(os.environ))  # None when the known pair is still the user's
```

The role `Hub User Manager` has no desk access. It may read, create and change User at permission
level 0, and read User at level 1, because the User roles table is a level 1 field. Each run sets those
rights again. It keeps a permission row that is already there, made by hand or by an earlier run, and
makes only a missing one. It deletes a row of the role on any other DocType or level.

## Environment keys

The company's site setup script passes each setting as an environment variable, never on a command
line. Each one comes from an `ERPNEXT_<NAME>` key of `secrets/<env>.env`, passed as `<NAME>`.

| Key | Read by | What it is |
| --- | --- | --- |
| `HUB_ERP_ENV` | `email.apply_email` | `dev` or `prod`: which `secrets/<env>.env` the settings came from. Dev may leave the SMTP keys empty |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SENDER` | `email.apply_email` | The mail server. Prod needs all five. Dev with `SMTP_HOST` empty makes no Email Account |
| `HUB_API_KEY`, `HUB_API_SECRET` | `load_known_pair` | The API pair the Hub holds now, if any |

## Install it in the ERPNext image

Hub Core ships this app as a small files-only image on GitHub's image registry (GHCR),
`ghcr.io/lateef-khan/hub-erp:<version>`, one tag for each release. `<version>` is the release tag
without the leading `v`: tag `v1.2.0` makes `hub-erp:1.2.0`. The image is `FROM scratch`: it holds the
app's source at `/hub_erp` and nothing else. It is not a base image. The company's ERPNext image still
starts from its own frappe_docker build, and copies the app in.

Hub Core is private, so the registry needs a login. Use a classic personal access token with
`read:packages`, the same token that reads the Hub Core NuGet and npm packages and the `hub-desk`
image:

```sh
echo "$HUB_CORE_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
```

The company's ERPNext Dockerfile, after frappe_docker's image and before the company app:

```dockerfile
# Which Hub Core release to take (for tag v1.2.0, 1.2.0): one with a hub-erp image, and the same
# version as the Hub's packages. Hub Core is private, so pulling the image needs a login.
ARG HUB_CORE_VERSION=unset
# registry (default) or local
ARG HUB_ERP_SOURCE=registry

# Both sources give the same files: /hub_erp.
FROM ghcr.io/lateef-khan/hub-erp:${HUB_CORE_VERSION} AS hub-erp-registry

FROM scratch AS hub-erp-local
COPY --from=hub-core hub_erp /hub_erp

FROM hub-erp-${HUB_ERP_SOURCE} AS hub-erp

# The company's frappe_docker image: Frappe and the apps in its apps.json.
FROM frappe

COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/hub_erp

# The company app, which names hub_erp in required_apps.
COPY --chown=frappe:root acme_custom apps/acme_custom
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/acme_custom

# frappe_docker wrote sites/apps.txt and built the assets before these apps were here. List every app
# again, and run Frappe's asset build for each new app: it links the app's public folder into assets/.
# The assets live in /home/frappe/frappe-bench/assets, and the entrypoint links sites/assets to them on
# every start, so link it the same way for the build.
RUN ls -1 apps > sites/apps.txt \
    && ln -s /home/frappe/frappe-bench/assets sites/assets \
    && bench build --app hub_erp \
    && bench build --app acme_custom \
    && rm sites/assets
```

Build it with the version:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> .
```

Then install the company app on the site. It brings `hub_erp` with it:

```sh
bench --site <site> install-app acme_custom
```

To take a newer Hub Core release, change `HUB_CORE_VERSION`, rebuild, and run `bench --site <site>
migrate`.

### Local development

To try a change to this app before there is a release, build from a checkout of Hub Core at
`../hub-core`. The Dockerfile reads its `erp-app` folder as a second build context instead of pulling
the image, and needs no login:

```sh
if [ -n "${HUB_CORE_LOCAL:-}" ]; then
  set -- --build-arg HUB_ERP_SOURCE=local --build-context hub-core=../hub-core/erp-app
else
  set -- --build-arg HUB_CORE_VERSION=<version>
fi
docker build "$@" .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/erp-app }` and `args: { HUB_ERP_SOURCE: local }` in an
override file that only local development uses, because Compose fails on a context path that does
not exist.

## Tests

The tests run with pytest alone: no bench, no site. `conftest.py` puts a mock in place of `frappe`,
and each test patches what it needs.

```sh
cd erp-app/hub_erp
python -m venv .venv && .venv/bin/pip install pytest jinja2
.venv/bin/python -m pytest
```

They prove the logic. They do not prove Frappe accepts the values; for that, install the app on a
site. Format with tabs: `ruff format` and `ruff check` read `pyproject.toml`. CI runs the tests and
ruff, and builds the files image.

## Layout

```
erp-app/
  Dockerfile                  the files image (ghcr.io/lateef-khan/hub-erp)
  hub_erp/                    the app (pyproject.toml, this README)
    conftest.py               puts a mock in place of frappe when it is not installed
    hub_erp/                  the Python package
      hooks.py  modules.txt  patches.txt  templates/
      hub_erp/                the Frappe Module "Hub ERP" (an empty package Frappe needs)
      <feature>/              front_door, hub_api, site_defaults, shared
        <thing>.py            the code
        types/<type_name>.py  the feature's types, one type per file
        __tests__/test_<thing>.py
```
