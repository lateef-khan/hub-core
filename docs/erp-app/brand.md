# Brand

`branding/` puts the company's name and logo where Frappe shows its own: System Settings and Website
Settings' app name (the page title and the "Login to" heading), the logo as Website Settings' logo,
splash, banner and favicon, and as Navbar Settings' logo. With Frappe CRM installed, FCRM Settings'
brand name, logo and favicon too. The standard email footer ("Sent via ERPNext") goes off, and the
website footer ("Built on Frappe") becomes "© <name>".

The logo File is found by its content, not its name (Frappe stores `acme-logo.png` as
`acme-logo4343a0.png`), so a second run inserts no File and makes no upload. The brand comes from the
environment keys `BRAND_NAME`, `BRAND_LOGO_FILE`, `BRAND_LOGO_PATH` and, when the company has a main
color, `BRAND_COLOR` (see [Environment keys](environment-keys.md#environment-keys)).

## Theme

One main color, the **Brand Color**, colors the Desk and the company's sign-in page. With no Brand Color,
nothing changes: Frappe's own look stays.

### How a company sets its color

Either way puts the color in Website Settings' **Brand Color** field (`hub_brand_color`, a Color field next
to the app logo, made by `brand_fields.py` on every install and migrate):

- `BRAND_COLOR=#015BB5` in the company's `brand/brand.env`. Site setup writes it with the name and logo.
  Left out, setup leaves the field as it is, so a color set by hand stays.
- Or by hand in **Website Settings**, Brand Color.

The value is `#RRGGBB`. Saving refuses a color white text cannot be read on (WCAG AA, 4.5:1: the primary
button has white text) and names its ratio; site setup stops on such a `BRAND_COLOR` the same way. A color
whose hue is close to a status color (green paid, amber waiting, red problem) is saved with a warning: a
primary button in it can be read as a status.

Why Website Settings: Frappe has no setting that colors the Desk. Navbar Settings' only color is the
announcement bar's. Website Theme's `primary_color` reaches only website pages, through a whole compiled
Bootstrap theme, and the shop already uses its own Website Theme ("Hub Shop"). Website Settings already holds the brand Frappe shows
(the app name and logo), and Frappe's Color field gives the picker.

### What the color changes

From the one color the browser makes every shade (CSS relative color syntax, `oklch(from ...)`, which needs
Chrome or Edge 119, Safari 16.4 or Firefox 128; an older browser keeps Frappe's look for those parts):

- **Desk** (`public/css/hub_desk_theme.css`), on Frappe 16's own design tokens, in light and dark: a soft
  tinted sidebar with icons in the main color and the selected item a stronger tint; filled primary
  buttons, checkboxes, the picked date, the progress bar and the focus ring; workspace links, the active
  tab's underline and the number in number cards in the main color; a very soft tint on the page head.
  Cool slate grays in place of Frappe's neutral ones, white cards on a tinted page, 6px corners on inputs
  and buttons, an AA placeholder, and filled status badges that keep their meaning colors.
- **Website pages built with frappe-ui** (`public/css/hub_web_theme.css`): the same grays and main color on
  frappe-ui's color names, inside an element with the class `hub-ui` (Hub Core's own frappe-ui pages and
  the company sign-in page). frappe-ui's solid `blue` button is the main button. Field lines are 3:1 on
  white. The shop's pages are not inside `hub-ui` and keep their look.
- **Digits**: tabular digits, so numbers line up in tables and totals. The font stays Frappe's own.

Frappe's own shadows and border colors stay: the theme sets no shadow and colors no line except the active
form tab's 1px underline. The main color shows as fills, tints, icons, text and buttons only.

### How it is loaded

`app_include_css` loads `/hub_desk_theme.css` on every Desk page and `web_include_css` loads
`/hub_web_theme.css` on every website page. Each is a `www` page (`branding/theme.py`), made for each
request: empty with no Brand Color; with one, it imports its theme file and sets
`--hub-brand`. A company page's own CSS can use `--hub-brand` and its shades `--hub-brand-text`,
`--hub-brand-tint`, `--hub-brand-soft`, `--hub-brand-hover` and `--hub-brand-press`.

Not done by the theme: frappe-charts draws chart colors from its own settings, so charts keep Frappe's
colors; Frappe paints Draft red (`indicator.js`), where red means a problem in the theme.
