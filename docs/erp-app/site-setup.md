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
| 1 | `site_setup/wizard.py` | Finishes the framework's first-run wizard with its `setup_complete`: language, time zone, country, currency and the Company, from `hub_erp_company`. The fiscal year is the one that holds the day it runs: it starts on `fiscal_year_start` and ends the day before the next start (default: the calendar year). The chart of accounts is `chart_of_accounts` (default `Standard`). A site that finished it is left alone |
| 2 | `service/apply.py` | On an ERP site: the service seeds (`seed_service`): the defaults, the RMA Types, the Resolution Types, the root group "All Issue Types" of the Issue Type tree, the Customer Group "Dealers", the contractor setup (the Supplier Group "Contractors", the service Items), the offer Notification, the dispatcher Assignment Rule (turned off) and the rights on a claim's Coverage Override. Some of them hang under what the wizard makes (the root Customer Group, the root Supplier Group, the Item Group "Services"), and the rights need roles made with the site's setup, so they run here, once, after the wizard and before the company steps. `after_install` runs before the wizard on a new site, so it makes only the service fields (`apply_service_fields`). `after_migrate` runs the seeds again, so a site gets the seeds a newer Hub Core adds, and changes nothing when they are all there. A seed that is saved already is left alone |
| 3 | `onboarding/` | Onboarding off: the step boxes on a module's page, and form tours. The wizard turns it on, so this runs after it, every time |
| 4 | `purchasing/` | On an ERP site: the purchasing fields and defaults (see [Purchasing settings](purchasing-settings.md#purchasing-settings)), the starting PO Email Template once (see [Purchasing](purchasing.md#purchasing)), and the "Draft Purchase Orders Ready" Notification once, with the company app's [role choices](access/index.md#role-choices). The wizard makes the "Material Issue" Stock Entry Type, so this runs after it |
| 4a | `service/review/` | On an ERP site: the review Workflows of Warranty Claim and Task, once, and Track Changes where the ERP has it off (see [Review Workflows](review-workflows.md#review-workflows)). The Workflows read the company app's [role choices](access/index.md#role-choices), which `after_install` cannot see yet, so they are made here |
| 4b | `service/desk/` | On an ERP site: the Service Desk Workspace and its home page, once, with the company app's [role choices](access/index.md#role-choices), and the front door's links and search flags (see [Service: the front door](service/front-door.md#service-the-front-door)) |
| 5 | `shop/` | On a site with Webshop: the shop's site defaults, the Website Theme "Hub Shop", the catalog rule's mark on Website Item and the order of the installed apps (see [Shop](shop/index.md)) |
| 6 | `help_menu/` | Hides Help menu rows that open the framework's About dialog or a framework or ERP page: About, Frappe Support, Documentation, User Forum, Frappe School, Report an Issue. Keeps System Health and every other row |
| 7 | `branding/` | The brand (see [Brand](brand.md#brand)) |
| 8 | `external_apps/` | Writes `hub_erp_external_apps` into External Apps Settings (see [External apps](external-apps.md#external-apps)). Without it: the record holds no app |
| 9 | `hub_api/` | The Hub's API user and its role (see [Run the front door](run-the-front-door.md#run-the-front-door)) |
| 9a | `ai_agents/shared_users.py` | The two old shared users, `hub-agent@erp.invalid` and `hub-ai@erp.invalid`, turned off when they are on; keys and roles left as they are (see [AI agent users](ai-agent-users.md#the-old-shared-users)) |
| 9b | `ai_agents/` | With `AI_AGENTS`: each agent of it and of `hub_erp_agents`, its role, user and key, made when missing; its first rights, once; its [AI Agent record](ai-agents.md#the-ai-agent-record); the user of an agent no longer listed turned off. A role or user that is there keeps its rights, roles and Enabled box. Without `AI_AGENTS` (a run by hand): skipped, and it says so (see [AI agent users](ai-agent-users.md#setup)) |
| 9c | `traces/sender.py` | The [trace sender](traces-outside.md#the-trace-sender): made with `OTEL_RECEIVER` true, else turned off |
| 10 | `access/module_access.py` | With `hub_erp_module_access`: names the modules no role lists, then sets every enabled user's blocked modules. Without it: skipped |
| 11 | `s3/` | With the S3 app and `S3_BUCKET`: the bucket and its [traces rule](traces-shipping.md#retention-in-the-bucket). Without the app: skipped, with a note |
| 12 | `hub_erp_setup_steps` | Each company step, in install order, then in the company app's own order. Each is called with the environment |

Each step changes only what differs, so a second run changes nothing. The wizard runs once per site,
so a change to `hub_erp_company` does not reach a site that finished it: change the Company in
the ERP. A company step runs last, so it may rely on every row above, the dealer group among them. It must keep the same rule: read and check its settings first, and change only
what differs.

A site that finished the wizard before it got this app needs no special case: `install-app` makes the fields, and the next site setup run makes the seeds.

Progress goes to stderr. Stdout holds the new keys, which the setup script writes: `HUB_API_PAIR <key> <secret>`
(`OPENWEBUI_DESK_ERP_API_KEY` and `OPENWEBUI_DESK_ERP_API_SECRET`), `AI_AGENT_PAIR <agent> <key> <secret>` and
`AI_AGENT_KEY <agent> <variable>` ([AI agent users](ai-agent-users.md#setup)), and `TRACE_SENDER_PAIR <key> <secret>`
(`ERPNEXT_OTEL_AUTH`). On any failure the run undoes its unsaved changes, prints the error and exits
with status 1. The setup wizard saves its own work, so a run that fails after it leaves the wizard done.
