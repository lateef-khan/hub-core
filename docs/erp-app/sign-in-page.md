# The company's sign-in page

A company app can put its own page at `/login`, in place of the look of framework's, for example a page built
with UI-kit. Hub Core draws nothing of it and names no company: it answers for `/login`, hands the page
framework's values, and keeps every part of signing in framework's. With no company page, `/login` is framework's
own, as before.

**The company page is responsible for drawing every sign-in method the site turns on.** When a company app names
a page, `/login` is always that page: the framework's page is not shown for two-factor, LDAP or a social login. The
page gets the facts it needs for each method that is on (see [What the page gets](#what-the-page-gets)), and
the framework's methods still do the work (see [Signing in](#signing-in)). A method the page does not draw cannot be
used at `/login`.

## Register the page

In the company app's `hooks.py`:

```python
hub_erp_sign_in_page = {
	"script": "/assets/acme_custom/sign_in/sign_in.js",
	"style": "/assets/acme_custom/sign_in/sign_in.css",
}
```

`script` is needed; `style` may be left out. Each is a path under `/assets/` (the page gets the build
version, so a new build is not read from the cache) or a framework bundle name (`sign_in.bundle.js`), found
in the build's manifest. The company app builds them; for a UI-kit page, a small Vite build of its own,
like Hub Core's `frontend/` (see [The UI-kit pages](frappe-ui-pages.md)). If two apps set the key, the
last installed app's wins.

## What the page gets

`front_door/sign_in_page.py` is a page renderer (`page_renderer` in `hooks.py`): it answers for `/login`
with Hub Core's page `www/hub_sign_in.html`. That page:

- runs the framework's `frappe.www.login.get_context` first. A signed-in person is sent on there, by framework's
  rule (to `redirect-to`, or their home), and never sees the page;
- has no navbar and no footer, and one element for the company page: `<main id="hub-sign-in" class="hub-ui">`.
  The class `hub-ui` brings the theme's UI-kit colors (see [Brand: Theme](brand.md#theme));
- loads the company's style in the head and its script at the end of the body, after framework's
  `frappe-web.bundle.js` and the site's `web_include_js`;
- puts the values the page draws from in `<script type="application/json" id="hub-sign-in-boot">`:

| Key | What it is | From |
| --- | --- | --- |
| `app_name` | The site's name, for the heading | framework's `get_context` (Website Settings, then System Settings) |
| `logo` | The logo's URL | framework's `get_context` (its `get_app_logo`) |
| `login_label` | What the user name field takes, such as "Email / Username" | framework's `get_context` |
| `login_with_email_link` | Whether the email link is on | framework's `get_context` (System Settings) |
| `password_sign_in` | Whether password sign-in is on. Off: show no password choice | framework's `get_context` (System Settings' "Disable Username/Password Login") |
| `signup` | Whether sign-up is open | framework's `get_context` (Website Settings) |
| `link_minutes` | How long an email link works | System Settings, else framework's 10 |
| `redirect_to` | Where to go after a password sign-in: a path on this site (one leading `/`) or an `http(s)` address on this site, after framework's `sanitize_redirect`. Anything else (another site, `//` or `/\` paths, `javascript:` and other schemes) is `null` | The `redirect-to` in the address |
| `link_expired` | `true` when the person came from an email link that did not work: show the "link no longer works" state and a way to get a new link | `/login?link=expired` |
| `two_factor` | `{"method": "OTP App" \| "SMS" \| "Email"}` when two-factor is on, else `null`: after the password, ask for the code | System Settings' "Enable Two Factor Auth" and "Two Factor Authentication method" |
| `ldap` | `{"enabled": true, "method": "frappe.integrations.doctype.ldap_settings.ldap_settings.login"}` when LDAP is on, else `null`: show an LDAP sign-in | framework's `get_context` (LDAP Settings) |
| `social_logins` | One `{"name", "provider_name", "auth_url", "icon"}` for each enabled Social Login Key with a client id, base URL and secret, else `[]`: a button per provider that goes to `auth_url`. `icon` is framework's icon HTML, or `null` | framework's `get_context` (Social Login Key) |

## Signing in

The page calls the framework's whitelisted methods, as framework's page does. So framework keeps the key check, the
email link's expiry and single use, the rate limit, the password lock and the Administrator break-glass
(`bench --site <site> browse --user Administrator`, see `front_door/passwords.py`).

| Action | Call | framework's answer |
| --- | --- | --- |
| Send the email link | `POST /api/method/frappe.www.login.send_login_link`, `email` | The same answer whether the email has an account or not, so the "sent" screen says "If <email> has an account, we sent it a link". HTTP 429 after too many tries in an hour (System Settings' rate limit) |
| Password sign-in | `POST /api/method/login`, `usr` and `pwd` | `{"message": "Logged In", "home_page": ...}`; then go to `redirect_to`, else `home_page`. HTTP 401 for a wrong password. When password sign-in is off, framework refuses it, the Administrator's too |
| Forgot password | `POST /api/method/frappe.core.doctype.user.user.reset_password`, `user` | Only when password sign-in is on |
| Two-factor code | After a password sign-in on a site with `two_factor`, framework answers with `verification` (its `method`, and `setup`, `prompt` or `qrcode`) and `tmp_id` in place of "Logged In". Then `POST /api/method/login` again with `otp` and `tmp_id` | `{"message": "Logged In", ...}` when the code is right |
| LDAP sign-in | `POST /api/method/<ldap.method>`, `usr` and `pwd` | framework's LDAP check signs the person in |
| Social login | Go to the provider's `auth_url` | The provider sends the person back to framework, which signs them in |

A guest's POST needs no CSRF token. The user name field of a password form is a text field, not an email
field, so `Administrator` can be typed.

The email link (`/signin?key=...`, see `front_door/sign_in_link.py`) is framework's `login_via_key`. A key that
works signs the person in and sends them on. A bad or expired key sends them to `/login?link=expired` while
a company page is drawn; otherwise framework's plain "Not Permitted" page stays.

## When framework's page stays

The framework's `/login` stays only when no installed app sets `hub_erp_sign_in_page`. Then the page at its own
address, `/hub_sign_in`, is not found. Hub Core's own `frappe` Social Login Key is made disabled, so it is never
in `social_logins`.

## After a framework upgrade

The page depends on framework's method names and answers above, and on `frappe.www.login.get_context` and
`sanitize_redirect`. Compare `frappe/www/login.py` and `frappe/templates/includes/login/login.js` after each
framework upgrade.
