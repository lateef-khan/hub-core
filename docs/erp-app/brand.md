# Brand

`branding/` puts the company's name and logo where the framework shows its own: System Settings and Website
Settings' app name (the page title and the "Login to" heading), the logo as Website Settings' logo,
splash, banner and favicon, and as Navbar Settings' logo. With Frappe CRM installed, FCRM Settings'
brand name, logo and favicon too. The standard email footer ("Sent via ERPNext") goes off, and the
website footer ("Built on Frappe") becomes "© <name>".

The logo File is found by its content, not its name (the framework stores `acme-logo.png` as
`acme-logo4343a0.png`), so a second run inserts no File and makes no upload. The brand comes from the
environment keys `BRAND_NAME`, `BRAND_LOGO_FILE`, `BRAND_LOGO_PATH` and, when the company has a theme,
`BRAND_ACCENT` and `BRAND_GRAY` (see [Environment keys](environment-keys.md#environment-keys)).

## Theme

The Desk and the company's sign-in page take their colors from two [Radix Colors](https://www.radix-ui.com/colors)
scales (MIT): an **Accent** and a **Gray**. With neither set, nothing changes: the framework's own look stays.

Radix gives each scale 12 steps, each with a fixed job: 1-2 backgrounds, 3-5 components, 6-8 borders, 9-10 solids,
11-12 text. Every scale has a light and a dark version, so one map of steps serves both modes. The theme follows Radix
and uses the steps as Radix ships them. Radix sets their contrast to its own targets in APCA (the contrast method
proposed for WCAG 3), so Hub Core moves no step: a solid is step 9 with white text, or with Radix's dark text on its
five bright scales (amber, yellow, lime, mint, sky); a border is step 6, 7 or 8; text is step 11 or 12.

### How a company sets its theme

Either way puts the scale names in Website Settings' **Accent** and **Gray** (`hub_accent`, `hub_gray`, Select fields
next to the app logo, made by `branding/brand_fields.py` on every install and migrate):

- `BRAND_ACCENT=indigo` and `BRAND_GRAY=slate` in the company's `brand/brand.env`. Site setup writes them with the name
  and logo. Left out, setup leaves the fields as they are, so a theme set by hand stays.
- Or by hand in **Website Settings**.

The accents are tomato, red, ruby, crimson, pink, plum, purple, violet, iris, indigo, blue, cyan, teal, jade, green,
grass, brown, orange, sky, mint, lime, yellow, amber, gold and bronze; the grays are gray, mauve, slate, sage, olive and
sand. Give both, or neither: saving one without the other is refused, and so is a name that is not a Radix scale at
setup. Radix pairs mauve with the red-to-violet accents and slate with iris to cyan.

`BRAND_COLOR` is not part of the theme. Only Chatwoot's chat widget reads it, because Chatwoot takes one hex color.

Why Website Settings: the framework has no setting that colors the Desk. Navbar Settings' only color is the
announcement bar's. Website Theme's `primary_color` reaches only website pages, through a whole compiled
Bootstrap theme, and the shop already uses its own Website Theme ("Hub Shop"). Website Settings already holds the brand
the framework shows (the app name and logo).

### What the theme changes

The gray paints almost everything; the accent shows only on small areas.

- **Desk** (`public/css/hub_desk_theme.css`), on the design tokens of the framework version 16, in light and dark. Light:
  the page is gray 2 and panels (cards, forms, lists, dialogs) are white. Dark: the page is gray 1 and panels gray 2,
  Radix Themes' own pairing, with menus and popovers on gray 3. Lines are gray 6 to 8, second text gray 11, text gray
  12. The accent: the primary button (step 9, hover 10), the selected sidebar item and list row (step 4), links (11),
  the focus ring (8, as Radix Themes draws it), checkboxes and the progress bar (9), the active form tab's line, and a
  workspace shortcut's count chip (step 3 fill, step 11 text). 6px corners on inputs and buttons, and tabular digits.
- **Status colors**: soft badges, step 3 fill and step 11 text, in Radix green (paid, completed), amber (waiting) and
  red (a problem). When the accent's step 9 is close to red's (OKLab distance x100 under 10, such as ruby or crimson),
  a problem shows in Radix tomato instead. An accent close to both red and tomato (tomato, red, ruby, orange) is saved
  with a warning, and setup says so: the problem color will look like the accent.
- **Charts**: the UI kit charts' first six colors are the accent, then other Radix scales at least 12 apart from each
  other (blue, teal, amber, plum, orange and so on), then the gray, each at step 9. The Traces page draws job runs in
  gray 9, API calls in the first chart color (the accent), failures in the problem color's step 9 and "(no value)" in
  gray 8.
- **Website pages built with the framework's UI kit** (`public/css/hub_web_theme.css`): the same steps, light only, on
  the kit's color names, inside an element with the class `hub-ui` (Hub Core's own UI kit pages and the company sign-in
  page). The kit's solid `blue` button is the primary button. The shop's pages are not inside `hub-ui` and keep their
  look.

### How it is loaded

`app_include_css` loads `/hub_desk_theme.css` on every Desk page and `web_include_css` loads `/hub_web_theme.css` on
every website page. Each is a `www` page (`branding/theme.py`), made for each request: empty with no theme; with one,
it imports its theme file and sets its inputs (`branding/radix.py`): `--hub-gray-1` to `-12`, `--hub-accent-1` to
`-12`, `--hub-accent-contrast`, the status steps and the chart colors, once for light and once for
`[data-theme="dark"]`. The theme files map the steps onto the framework's tokens and name no color of their own.

The scales are `branding/data/radix_colors.json`, made from the npm package `@radix-ui/colors` by
`branding/refresh_radix.py`, with Radix's notice in `branding/data/RADIX-COLORS-LICENSE`.

A company page's own CSS can use the inputs, and the older names `--hub-brand` (accent 9), `--hub-brand-on`,
`--hub-brand-text` (11), `--hub-brand-tint` (2), `--hub-brand-soft` (4), `--hub-brand-hover` and `--hub-brand-press` (10).

Not done by the theme: the Desk's own dashboard charts (frappe-charts) draw from their own settings and keep the
framework's colors; the framework paints Draft red (`indicator.js`), where red means a problem in the theme.
