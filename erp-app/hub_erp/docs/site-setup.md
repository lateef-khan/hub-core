# Site setup

`site_setup.run.run` brings a site to the state the company app's hooks and the environment describe.
The company's site setup script runs it after it makes the site and installs the apps:

```sh
bench --site <site> execute hub_erp.site_setup.run.run
```

It first reads and checks every setting it needs: `hub_erp_company`, the brand keys, the external apps,
the S3 keys (only with the S3 app installed), the Hub's known API pair, the module map and the list of
company steps. A missing or wrong one stops it before it changes anything. Then it runs, in this order:

| Order | Step | Does |
| --- | --- | --- |
| 1 | `site_setup/wizard.py` | Finishes Frappe's first-run wizard with Frappe's own `setup_complete`: language, time zone, country, currency and the Company, from `hub_erp_company`. The fiscal year is the one that holds the day it runs: it starts on `fiscal_year_start` and ends the day before the next start (default: the calendar year). The chart of accounts is `chart_of_accounts` (default `Standard`). A site that finished it is left alone |
| 2 | `onboarding/` | Onboarding off: the step boxes on a module's page, and form tours. The wizard turns it on, so this runs after it, every time |
| 3 | `purchasing/` | On a site with ERPNext: the purchasing fields and defaults (see [Purchasing settings](purchasing-settings.md#purchasing-settings)), and the starting PO Email Template once (see [Purchasing](purchasing.md#purchasing)). The wizard makes the "Material Issue" Stock Entry Type, so this runs after it |
| 4 | `shop/` | On a site with Webshop: the shop's site defaults, the Website Theme "Hub Shop", the catalog rule's mark on Website Item and the order of the installed apps (see [Shop](shop.md#shop)) |
| 5 | `help_menu/` | Hides the Help menu rows that open Frappe's About dialog or a Frappe or ERPNext page: About, Frappe Support, Documentation, User Forum, Frappe School, Report an Issue. Keeps System Health and every other row |
| 6 | `branding/` | The brand (see [Brand](brand.md#brand)) |
| 7 | `external_apps/` | Writes `hub_erp_external_apps` into External Apps Settings (see [External apps](external-apps.md#external-apps)). Without it: the record holds no app |
| 8 | `hub_api/` | The Hub's API user and its role (see [Run the front door](run-the-front-door.md#run-the-front-door)) |
| 9 | `module_access/` | With `hub_erp_module_access`: names the modules no role lists, then sets every enabled user's blocked modules. Without it: skipped |
| 10 | `s3/` | With the S3 app installed and `S3_BUCKET` set: the bucket. Without the app: skipped, and it says so |
| 11 | `hub_erp_setup_steps` | Each company step, in install order, then in the company app's own order. Each is called with the environment |

Each step changes only what differs, so a second run changes nothing. The wizard runs once per site,
so a change to `hub_erp_company` does not reach a site that finished it: change the Company in
ERPNext. A company step must keep the same rule: read and check its settings first, and change only
what differs.

Progress goes to stderr. The only line on stdout is `HUB_API_PAIR <key> <secret>`, printed when the Hub
API user got a new key; the setup script writes it to the Hub's `Auth:Erp:ApiKey` and
`Auth:Erp:ApiSecret`. On any failure the run undoes its unsaved changes, prints the error and exits
with status 1. The setup wizard saves its own work, so a run that fails after it leaves the wizard done.
