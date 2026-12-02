# External apps

An external app is an app the drawer opens in a frame inside the ERP, such as Desk (Chatwoot) or the
Hub's chat. Its tile shows in the apps screen and the app switcher, with the ERP page head above
the frame: the app's icon at the left (a click goes Home) and a menu with Open in new tab.
The company lists them in `hub_erp_external_apps`:

| Field | What it is |
| --- | --- |
| `app_id` | The last part of the tile's route, `/desk/external-app/<app_id>`. Lower case letters, digits and hyphens. Each once |
| `title` | The tile's name and the page title |
| `logo` | The tile's icon: `/assets/<app>/<path under the app's public folder>`. The company app ships its own icons |
| `url` | What the frame loads. `{hub_url}` and `{desk_url}` are the site config keys of those names, which `setup.apply` writes (see [Run the front door](run-the-front-door.md#run-the-front-door)). Send each one through the app's own sign-in page, such as `{hub_url}/signin?returnUrl=...`, so a shared computer never opens an app as the last person who used it |
| `roles` | A list of roles. A user needs one of them; Administrator needs none. None: Administrator only |

Site setup (step 5) checks the list and writes it into the External Apps Settings record, a Single
DocType with one External App row per app. The list is code: a row added by hand in the record is gone
after the next setup run, and a record that already holds the list is not saved. Setup stops before it
changes anything on a field it does not know, a field that is not text, roles that are not a list, an `app_id` that is not lower
case letters, digits and hyphens or is there twice, no title or URL, or a placeholder other than
`{hub_url}` and `{desk_url}`. Saving the record in the desk runs the same checks.

What a user sees:

- **The tile** shows only for a user with one of the app's roles, and only while the site config has
  every address its `url` names, so no tile shows before `setup.apply` ran. The boot
  entries are added in `extend_bootinfo`, which the framework runs after it reads the cached boot, so a change
  to the record or the site config reaches a signed-in user on the next page load. `get_apps` adds the
  same entries.
- **The page** `external-app` (`hub_erp/page/external_app/`) asks
  `hub_erp.external_apps.apps.get_external_app` for the app's title, icon and address on every visit, and
  shows "You do not have access to this app." when the user lacks the role. Each app's frame is built
  once and kept, hidden, while the user is elsewhere in the desk, so going back to an app does not
  sign the user in to it again (Desk starts a new session on every sign-in).
- **Sign-out** (`public/js/sign_out_fan_out.js`): when a user signs out of the ERP, the desk first loads
  the Hub's `<hub_url>/desk/sign-out-chat` and, with `desk_url` set, Desk's `<desk_url>/hub/sign-out` in
  hidden frames, and waits up to 3 seconds for each. So a kept frame does not stay signed in. The Hub's
  page runs on the Hub's origin, the one Open WebUI keeps its sign-in on: it posts `POST /api/v1/auths/signout`
  (Open WebUI v0.13.0 signs out only on POST) with the token the app keeps in `localStorage`, then removes
  that token. Without Redis, Open WebUI does not revoke the token on the server (`invalidate_token` writes
  a revocation key only when Redis is set), so a copy of the token stays valid until it expires.
  A site without front-door setup signs out of the ERP only.

The page and the script are files of this app, so the image runs `bench build --app hub_erp`.

## Moving the DocTypes from the company's own app

A company whose own app already holds the DocTypes External App and External Apps Settings and the page
`external-app` (an earlier custom app did) moves them to this app with no patch. The names of the
DocTypes, their fields and the page are the same here, so the framework's `bench migrate` takes them as this
app's: it sets their module to "Hub ERP", and the record, its rows and the `/desk/external-app/<app_id>`
routes stay as they are.

Ship both changes in one deploy, and run `bench migrate`:

1. Take the Hub Core release with `external_apps/`.
2. In the company app, delete the two DocType folders, the page folder and the code that served them,
   and move the app list into `hub_erp_external_apps`. Take out its own `extend_bootinfo` for the tiles,
   its `get_apps` entries and its sign-out script: this app now does those.

When the company app still has its copies, the last installed app's files win: `bench migrate` puts the
DocTypes back in the company's module, and the company's code and this app's both serve the tiles. The
data is not lost, and the next `bench migrate` after the company app drops its copies moves them to
"Hub ERP" again. Then run site setup, which finds the record already holds the list and saves nothing.
