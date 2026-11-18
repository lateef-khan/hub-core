# The company's sign-in page

A company app can put its own page at `/login`, in place of the look of Frappe's, for example a page built
with frappe-ui. Hub Core draws nothing of it and names no company: it answers for `/login`, hands the page
Frappe's values, and keeps every part of signing in Frappe's. With no company page, `/login` is Frappe's
own, as before.

## Register the page

In the company app's `hooks.py`:

```python
hub_erp_sign_in_page = {
	"script": "/assets/acme_custom/sign_in/sign_in.js",
	"style": "/assets/acme_custom/sign_in/sign_in.css",
}
```

`script` is needed; `style` may be left out. Each is a path under `/assets/` (the page gets the build
version, so a new build is not read from the cache) or a Frappe bundle name (`sign_in.bundle.js`), found
in the build's manifest. The company app builds them; for a frappe-ui page, a small Vite build of its own,
like Hub Core's `frontend/` (see [The frappe-ui pages](frappe-ui-pages.md)). If two apps set the key, the
last installed app's wins.

## What the page gets

`front_door/sign_in_page.py` is a page renderer (`page_renderer` in `hooks.py`): it answers for `/login`
with Hub Core's page `www/hub_sign_in.html`. That page:

- runs Frappe's own `frappe.www.login.get_context` first. A signed-in person is sent on there, by Frappe's
  rule (to `redirect-to`, or their home), and never sees the page;
- has no navbar and no footer, and one element for the company page: `<main id="hub-sign-in" class="hub-ui">`.
  The class `hub-ui` brings the theme's frappe-ui colors (see [Brand: Theme](brand.md#theme));
- loads the company's style in the head and its script at the end of the body, after Frappe's
  `frappe-web.bundle.js` and the site's `web_include_js`;
- puts the values the page draws from in `<script type="application/json" id="hub-sign-in-boot">`:

| Key | What it is | From |
| --- | --- | --- |
| `app_name` | The site's name, for the heading | Frappe's `get_context` (Website Settings, then System Settings) |
| `logo` | The logo's URL | Frappe's `get_context` (its `get_app_logo`) |
| `brand_color` | The Brand Color, `#RRGGBB`, or empty | Website Settings (see [Brand: Theme](brand.md#theme)) |
| `login_label` | What the user name field takes, such as "Email / Username" | Frappe's `get_context` |
| `login_with_email_link` | Whether the email link is on | Frappe's `get_context` (System Settings) |
| `password_sign_in` | Whether password sign-in is on. Off: show no password choice | Frappe's `get_context` (System Settings' "Disable Username/Password Login") |
| `signup` | Whether sign-up is open | Frappe's `get_context` (Website Settings) |
| `link_minutes` | How long an email link works | System Settings, else Frappe's 10 |
| `redirect_to` | Where to go after a password sign-in, made safe by Frappe's `sanitize_redirect` (another site's address becomes `/desk`), or `null` | The `redirect-to` in the address |
| `link_expired` | `true` when the person came from an email link that did not work: show the "link no longer works" state and a way to get a new link | `/login?link=expired` |

## Signing in

The page calls Frappe's own whitelisted methods, as Frappe's page does. So Frappe keeps the key check, the
email link's expiry and single use, the rate limit, the password lock and the Administrator break-glass
(`bench --site <site> browse --user Administrator`, see `front_door/passwords.py`).

| Action | Call | Frappe's answer |
| --- | --- | --- |
| Send the email link | `POST /api/method/frappe.www.login.send_login_link`, `email` | The same answer whether the email has an account or not, so the "sent" screen says "If <email> has an account, we sent it a link". HTTP 429 after too many tries in an hour (System Settings' rate limit) |
| Password sign-in | `POST /api/method/login`, `usr` and `pwd` | `{"message": "Logged In", "home_page": ...}`; then go to `redirect_to`, else `home_page`. HTTP 401 for a wrong password. When password sign-in is off, Frappe refuses it, the Administrator's too |
| Forgot password | `POST /api/method/frappe.core.doctype.user.user.reset_password`, `user` | Only when password sign-in is on |

A guest's POST needs no CSRF token. The user name field of a password form is a text field, not an email
field, so `Administrator` can be typed.

The email link (`/signin?key=...`, see `front_door/sign_in_link.py`) is Frappe's `login_via_key`. A key that
works signs the person in and sends them on. A bad or expired key sends them to `/login?link=expired` while
a company page is drawn; otherwise Frappe's plain "Not Permitted" page stays.

## When Frappe's page stays

The company page is drawn only when the site signs in in ways it draws. Frappe's own `/login` stays when:

- no installed app sets `hub_erp_sign_in_page`;
- two-factor sign-in is on (System Settings);
- LDAP is on (LDAP Settings);
- a Social Login Key is enabled (Hub Core's own `frappe` key is made disabled, so it does not count).

At its own address, `/hub_sign_in`, the page is not found when `/login` is Frappe's.

## After a Frappe upgrade

The page depends on Frappe's method names and answers above, and on `frappe.www.login.get_context` and
`sanitize_redirect`. Compare `frappe/www/login.py` and `frappe/templates/includes/login/login.js` after each
Frappe upgrade.
