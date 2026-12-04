# Brand

One folder for the company's name, logo and links. Every app's setup reads it, so a rename or a new
logo is one edit here and one `setup` run per app.

- `brand.env`: the settings. Tracked, because they are settings, not secrets. One `KEY=value` per
  line, no quotes. Hub Core's `hub/brand/value.sh BRAND_NAME` prints one value, and stops with an
  error when a key is missing, so a typo cannot blank an app's name.
- `logos/`: the logo files. `BRAND_LOGO_FILE` in `brand.env` names the one the apps use.

| Key | Chatwoot (`just chatwoot setup`, the image) | the ERP (`just erpnext setup`) |
| --- | --- | --- |
| `BRAND_NAME` | `BRAND_NAME` | System, Website and CRM settings |
| `BRAND_SHORT_NAME` | `INSTALLATION_NAME`, as "<short> Desk"; the bot "<short> AI" and the Platform App "<short> Hub" | |
| `BRAND_WEBSITE_URL` | `BRAND_URL`, `WIDGET_BRAND_URL` | |
| `BRAND_ACCENT`, `BRAND_GRAY` | | Website Settings' Accent and Gray: the theme of the Desk and the sign-in page, two Radix Colors scale names |
| `BRAND_COLOR` | The widget colour of each Website inbox that `just chatwoot setup` makes from `chatwoot/inboxes.tsv` | |
| `BRAND_LOGO_FILE` | `LOGO`, `LOGO_DARK`, `LOGO_THUMBNAIL`, and the tab icons baked into the image | Website, Navbar and CRM settings |

A new logo in Chatwoot needs a new image before `setup`: `just chatwoot up` on a laptop, or a new release tag for production (CI builds the image, then `prod-update` pulls it).

`BRAND_ACCENT` and `BRAND_GRAY` name two [Radix Colors](https://www.radix-ui.com/colors) scales: an accent (`tomato`,
`red`, `ruby`, `crimson`, `pink`, `plum`, `purple`, `violet`, `iris`, `indigo`, `blue`, `cyan`, `teal`, `jade`, `green`,
`grass`, `brown`, `orange`, `sky`, `mint`, `lime`, `yellow`, `amber`, `gold`, `bronze`) and a gray (`gray`, `mauve`,
`slate`, `sage`, `olive`, `sand`). Give both, or neither: left out, the ERP keeps the theme its Website Settings has.

`BRAND_COLOR` is one `#RRGGBB` colour, and it is optional. Only Chatwoot's chat widget reads it, because Chatwoot takes one
hex. Left out, Chatwoot keeps its widget colour.
