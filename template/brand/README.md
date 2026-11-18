# Brand

One folder for the company's name, logo and links. Every app's setup reads it, so a rename or a new
logo is one edit here and one `setup` run per app.

- `brand.env`: the settings. Tracked, because they are settings, not secrets. One `KEY=value` per
  line, no quotes. Hub Core's `hub/brand/value.sh BRAND_NAME` prints one value, and stops with an
  error when a key is missing, so a typo cannot blank an app's name.
- `logos/`: the logo files. `BRAND_LOGO_FILE` in `brand.env` names the one the apps use.

| Key | Chatwoot (`just chatwoot setup`, the image) | ERPNext (`just erpnext setup`) |
| --- | --- | --- |
| `BRAND_NAME` | `BRAND_NAME` | System, Website and CRM settings |
| `BRAND_SHORT_NAME` | `INSTALLATION_NAME`, as "<short> Desk"; the bot "<short> AI" and the Platform App "<short> Hub" | |
| `BRAND_WEBSITE_URL` | `BRAND_URL`, `WIDGET_BRAND_URL` | |
| `BRAND_COLOR` | The widget colour of each Website inbox that `just chatwoot setup` makes from `chatwoot/inboxes.tsv` | Website Settings' Brand Color, the colour of the Desk and the sign-in page |
| `BRAND_LOGO_FILE` | `LOGO`, `LOGO_DARK`, `LOGO_THUMBNAIL`, and the tab icons baked into the image | Website, Navbar and CRM settings |

A new logo in Chatwoot needs a new image before `setup`: `just chatwoot up` on a laptop, or a new release tag for production (CI builds the image, then `prod-update` pulls it).

`BRAND_COLOR` is one `#RRGGBB` colour, and it is optional. Left out, Chatwoot keeps its widget colour and ERPNext keeps its Brand Color.

## Moving from `BRAND_PRIMARY_COLOR`

An older version of this template wrote `BRAND_PRIMARY_COLOR=oklch(...)` in `brand.env`. Nothing reads it now. When your repo takes this version, change `brand/brand.env` yourself: delete the `BRAND_PRIMARY_COLOR` line and add `BRAND_COLOR=#RRGGBB`. The old colour as hex: `oklch(0.48 0.16 255.5)` is `#015BB5`. `hub/chatwoot/oklch-hex.sh` is gone; to turn another OKLCH colour into hex, use a browser or any colour converter.
