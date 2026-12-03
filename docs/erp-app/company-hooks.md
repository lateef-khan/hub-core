# The company app's hooks

The company's framework app sets these keys in its `hooks.py`. It names `hub_erp` as a
required app, so `bench install-app <company app>` installs `hub_erp` first:

```python
required_apps = ["hub_erp"]

hub_erp_roles = ["Acme-Admin", "Acme-Staff", "Support Team"]
hub_erp_client_id = "acme-hub"
hub_erp_client_name = "Acme AI"
hub_erp_email_account = "Acme Outgoing"

hub_erp_company = {
	"company_name": "Acme Manufacturing",
	"company_abbr": "AM",
	"country": "United States",
	"currency": "USD",
	"time_zone": "America/Chicago",
	"language_code": "en",
}
hub_erp_setup_steps = ["acme_custom.parts.setup.run"]
hub_erp_module_access = {
	"All": ["Desk", "Contacts", "Communication", "Utilities"],
	"Sales User": ["Selling", "CRM", "FCRM"],
	"Stock User": ["Stock"],
	"System Manager": ["Setup", "Core", "Users", "Custom", "Acme Custom"],
}
hub_erp_first_name_usernames = True
hub_erp_external_apps = [
	{
		"app_id": "desk",
		"title": "Desk",
		"logo": "/assets/acme_custom/images/app_drawer/desk.svg",
		"url": "{desk_url}",
		"roles": ["Support Team"],
	},
]
hub_erp_role_choices = ["acme_custom.access.role_choices.role_choices"]
```


The keys, one table per kind:

- [Setup keys](company-hooks-setup.md): the sign-in, the company, setup steps, modules, users, the app drawer, roles and the sign-in page
- [Feature keys](company-hooks-features.md): the functions and lists that service, ordering, search, tax, maps and job spans read
- [Shipping keys](company-hooks-shipping.md): fulfillment points, the partner send and cancel, carriers and Integration Request retries

The framework gathers a hook key from every installed app, in install order. For a list key, this app takes
the values of every app together, each once; the setup steps and the external apps keep that order,
then each app's own order (an external app's `app_id` given twice stops setup). For a one-value key,
the last installed app wins, which is the company app. A dict key is read field by field: each field of `hub_erp_company` is the last installed app's,
and each role of `hub_erp_module_access` has the modules of every app together. Give a dict's lists
as lists, not sets. A function that needs a key that no app sets stops with
`Set <key> in the company app's hooks.py.` (for `hub_erp_company`, `Set <field>, ... in
hub_erp_company in the company app's hooks.py.`), before it changes anything.

The framework's hooks follow its rules:

- **`doc_events` all run.** This app's User `before_validate` gives the Person id and, with
  `hub_erp_first_name_usernames`, the username; its User `validate` sets the blocked modules; its Item
  `before_validate` gives the item-code barcode (when the Stock Settings checkbox is on); its Item
  `validate` fills `supplier_part_numbers` and the spec attribute rows, and checks their values. The
  company app may add its handlers for User or Item; all run.
- **`boot_session`, `extend_bootinfo`, `after_migrate`, `before_request`, `before_job`, `after_job` and
  `app_include_js` all run,** this app's first, since the company app installs after it.
- **Templates: the last installed app wins.** This app's `templates/emails/login_with_email_link.html`
  replaces the framework's. A company app that ships the same path replaces this app's. After a framework
  upgrade, compare the two.
- **`override_whitelisted_methods` has one winner,** the app that loads last. This app owns every method
  in `override_whitelisted_methods` in its `hooks.py` (the search, the app drawer, the S3 file, the shop and the
  email sign-in among them). The company app must not
  override any of them. One that does replaces this app's function, so its own must call this app's
  function. To add a tile to the drawer, use `hub_erp_external_apps` instead.

## Ask first

The questions a person answers before a Hub Core action runs are in [Ask first](company-hooks-ask-first.md).
