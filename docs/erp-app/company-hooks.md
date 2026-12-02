# The company app's hooks

The company's own framework app sets these keys in its `hooks.py`. It also names `hub_erp` as a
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

| Key | Kind | Used by | What it is |
| --- | --- | --- | --- |
| `hub_erp_roles` | list | `setup.apply` | The roles that may sign in to the Hub: the OAuth Client's allowed roles. `apply` makes each one the site lacks, with desk access. A role that is there, such as the ERP's `Support Team`, is left as it is |
| `hub_erp_client_id` | one value | `setup.apply` | The OAuth Client's name |
| `hub_erp_client_name` | one value | `setup.apply` | The OAuth Client's app name: the Hub's name |
| `hub_erp_email_account` | one value | `email.apply_email` with an SMTP host | The name of the outgoing Email Account |
| `hub_erp_company` | dict | `site_setup.run` | The setup wizard's answers: `company_name`, `company_abbr` (at most 10 characters), `country`, `currency`, `time_zone` and `language_code` (a framework language code such as `en`). All six are needed. Two more may be left out: `fiscal_year_start`, the month-day the fiscal year starts on (such as `04-01` for April to March; default `01-01`, a calendar year), and `chart_of_accounts`, an ERP chart name (default `Standard`) |
| `hub_erp_setup_steps` | list, in order | `site_setup.run` | The company app's own setup steps, as dotted paths. Each is a function that takes the environment (a mapping) and returns a line for the log, or None. They run after this app's steps (see [Site setup](site-setup.md#site-setup)). None: no company steps |
| `hub_erp_module_access` | dict of lists | `module_access` | Each role, and the modules it shows (the lines of each app's `modules.txt`). `All` lists the modules every user sees. List a module only System Manager should see under `System Manager`, so setup does not report it as unmapped. None: nothing here changes a user's modules (see [Module access](module-access.md#module-access)) |
| `hub_erp_first_name_usernames` | `True` or `False` | `usernames` | `True`: a new user's username is their first name (see [Usernames](usernames.md#usernames)). None or `False`: the framework's usernames |
| `hub_erp_hide_contractor_hours` | `True` or `False` | `service` | `True`: Field Service's Finish form has no "Hours on site" for a contractor, as for a company that pays a flat rate (see [Service: Field Service](service/field-service.md#a-contractors-field-service)). None or `False`: the field is there and needs hours |
| `hub_erp_external_apps` | list of dicts, in order | `site_setup.run` | The apps the drawer opens in a frame inside ERP. Each dict has `app_id`, `title`, `logo`, `url` and `roles` (see [External apps](external-apps.md#external-apps)). None: no external apps |
| `hub_erp_service_history` | list of functions | `service` | Functions that add events to a unit's Service History: `service_history(serial_no)` returns a list of `HistoryEvent` (see [Service: installed base](service/installed-base.md#service-installed-base)). hub_erp's own sources are named under this key in its `hooks.py`; yours run with them. None: only those |
| `hub_erp_fulfillment_point` | list of functions | `shipping` | Functions that may replace the proposal for a Sales Order line that has no point and whose order has none. The proposal, `proposed_point`, is worked out first: the point of the order's Shipping Rule, when it has one that is not disabled, else the site's default point. `(sales_order, line, proposed_point)` returns a point name, or None to keep `proposed_point`. The first name wins (see [Fulfillment points](fulfillment-points.md#which-point-a-line-gets)). None: every such line gets `proposed_point` |
| `hub_erp_partner_send` | list of functions | `shipping` | Functions that send a Partner point's work to its partner. When a submitted order's lines on a Partner point are With partner and their stock is reserved, a background job makes a draft Delivery Note of them (the partner send) and the send's Integration Request, then calls the functions in install order with `(request, note, point)`: the Integration Request (its `request_id` is the reference to give the partner; a function may keep the partner's answer in its `output`), the Delivery Note (its `items` are the lines, each with its `so_detail`; `note.items[0].against_sales_order` is the order) and the Fulfillment Point (`point.partner` is the Supplier). When the partner ships, the integration fills the note's `transporter` and `lr_no` and submits it; a lower quantity on a line leaves the rest in a new draft note under the same reference. A function returns True when it sent it, or None when the partner is not its own. It raises `PartnerRefused` (`hub_erp.shipping.types.partner_refused`) when the partner says no; any other exception is a failure that is tried again and goes to the Error Log (see [Fulfillment points](fulfillment-points.md#sending-work-to-a-partner)). None: nothing is sent |
| `hub_erp_partner_cancel` | list of functions | `shipping` | Functions that cancel a partner send at its partner, when a person uses Cancel at partner on the note. The same shape and answers as `hub_erp_partner_send`, with the cancel's Integration Request under the same `request_id`: True when the partner cancelled it (the note is then discarded), `PartnerRefused` when it will not (it has shipped). An order whose send the partner holds cannot be cancelled until this succeeds. A company that sets `hub_erp_partner_send` sets this too, as a Medusa provider implements `cancelFulfillment`; for a partner that cannot answer by system, the company writes one (for example one that emails the partner and returns True). None: Cancel at partner fails, and is tried again, for a send the partner holds |
| `hub_erp_carrier_transporters` | dict | `shipping` | The company's carrier texts, each with its Transporter (a Supplier): `{"UPS": "United Parcel Service", "UPS Ground": "United Parcel Service"}`. The shipped step sets a note's Transporter from the carrier text a partner or label program sends, compared without regard to case. A text not in it may still be a Transporter's own name or Supplier Name (see [Fulfillment points](fulfillment-points.md#shipped-the-way-back-in)). None: only a Transporter's own name or Supplier Name |
| `hub_erp_integration_retry` | dict of service to function | `integration_request` | The function that retries a failed Integration Request of each Integration Request Service, for its Retry button: `retry(request)` gets the Integration Request and calls again under the same Request ID. hub_erp names its own (`Partner send`, `Partner cancel`); a company app adds a service of its own, and its value for a service wins. None: Retry only on hub_erp's services |
| `hub_erp_order_exclusions` | list of functions | `ordering` | Functions that leave parts out of the ordering job's drafts: each takes the list of due `OrderPart` once per run and returns the item codes to leave out (see [Ordering](ordering.md#ordering)) |
| `hub_erp_agent_rights` | list of functions | `ai_agents` | Functions that return the first rights of the AI agents' roles: `{agent: {DocType: [rights]}}`, such as `{"mail-drafter": {"Customer": ["read"]}}`. Each right is a level 0 right, given once per role, DocType and right, so an admin's later change lasts. A right framework does not have stops setup (see [AI agent users](ai-agent-users.md#first-rights)). None: a new agent role has no rows, and an admin gives them |
| `hub_erp_role_choices` | list of functions | `access` | Functions that return role choices (`hub_erp.access.types.role_choice.RoleChoice`): the roles a Hub Core screen or action uses, such as the role that opens Field Service. Each row replaces Hub Core's row for its key, and a later app's row for the same key wins. A row with a key Hub Core does not know, with no role, or with two roles for `warranty_approver` stops with an error that names the key (see [Role choices](access.md#role-choices)). None: Hub Core's defaults, the ERP roles it always used |
| `hub_erp_search_rules` | list of functions | `search` | Functions that return search rules (`hub_erp.search.rule.SearchRule`) for the company's DocTypes, or for a stock or Hub Core DocType whose rule the company replaces. A later app's rule for the same DocType wins. Each DocType's Link boxes with no query of their own then use its rule, through Hub Core's search router (see [Search](search.md#one-door)); no `standard_queries` entry is needed. None: Hub Core's rules only |
| `hub_erp_tax_providers` | dict | `tax_service` | The tax services Tax Service Settings offers: a name and the dotted path of a `TaxProvider` class (see [Tax service](tax-service.md)) |
| `hub_erp_state_fields` | dict of dicts | `state_list` | The State / Province boxes: each DocType, its state field and where its country comes from, a field of the same document or `System Settings` for the site's country. hub_erp names its own; a company app adds its own, and its country for the same DocType and field wins; a blank country takes the row out. Add the save check to the company app's `doc_events` for its DocTypes (see [State / Province](state-province.md#adding-a-box)) |
| `hub_erp_address_services` | dict | `geolocation` | The address services Geolocation Settings offers, for suggestions and geocoding: a name and the dotted path of each (see [Maps](maps.md)) |
| `hub_erp_ask_first` | dict of lists | `ask_first` | The questions a person answers before a Hub Core action runs, by the action's name: framework dialog fields, each with an optional `options_method`. The answers go with the action, and the company's own code reads them while it runs (see [Ask first](#ask-first)). None: every action runs at once, as before |
| `hub_erp_sign_in_page` | dict | `front_door` | The company's own sign-in page at `/login`: `script`, and optionally `style`, each a path under `/assets/` or a framework bundle name. Hub Core draws it in its own page with framework's sign-in values, and signing in stays framework's (see [The company's sign-in page](sign-in-page.md)). None: the framework's `/login` |

Framework gathers a hook key from every installed app, in install order. For a list key, this app takes
the values of every app together, each once; the setup steps and the external apps keep that order,
then each app's own order (an external app's `app_id` given twice stops setup). For a one-value key,
the last installed app wins, which is the company app. A dict key is read field by field: each field of `hub_erp_company` is the last installed app's,
and each role of `hub_erp_module_access` has the modules of every app together. Give a dict's lists
as lists, not sets. A function that needs a key that no app sets stops with
`Set <key> in the company app's hooks.py.` (for `hub_erp_company`, `Set <field>, ... in
hub_erp_company in the company app's hooks.py.`), before it changes anything.

The framework's hooks follow framework's rules:

- **`doc_events` all run.** This app's User `before_validate` gives the Person id and, with
  `hub_erp_first_name_usernames`, the username; its User `validate` sets the blocked modules; its Item
  `before_validate` gives the item-code barcode (when the Stock Settings checkbox is on); its Item
  `validate` fills `supplier_part_numbers` and the spec attribute rows, and checks their values. The
  company app may add its own handlers for User or Item; all run.
- **`boot_session`, `extend_bootinfo`, `after_migrate`, `before_request`, `before_job` and
  `app_include_js` all run,** this app's first, since the company app installs after it.
- **Templates: the last installed app wins.** This app's `templates/emails/login_with_email_link.html`
  replaces framework's. A company app that ships the same path replaces this app's. After a framework
  upgrade, compare it with framework's.
- **`override_whitelisted_methods` has one winner,** the app that loads last. This app owns every method
  in `override_whitelisted_methods` in its `hooks.py` (the search, the app drawer, the S3 file, the shop and the
  email sign-in among them). The company app must not
  override any of them. One that does replaces this app's function, so its own must call this app's
  function itself. To add a tile to the drawer, use `hub_erp_external_apps` instead.

## Ask first

A company may need a person to answer something before a Hub Core action runs. Example: a company whose packers share one login, so
Print pick sheets asks who picked the orders. The company names the questions in `hub_erp_ask_first`, by the action's name.
Each question is a framework dialog field (a dict, as for `frappe.ui.Dialog`), plus an optional `options_method`:

```python
hub_erp_ask_first = {
	"make_pick_sheets": [
		{
			"fieldname": "packer",
			"label": "Picked By",
			"fieldtype": "Select",
			"options_method": "acme_custom.shipping.packers.packer_options",
			"reqd": 1,
		},
	],
}
```

| Action name | Action |
| --- | --- |
| `make_pick_sheets` | "Print pick sheets" in the Sales Order list (`shipping/actions.py`) |

A question has only these keys: `fieldname` (required), `fieldtype` (required), `label`, `options`, `options_method` and
`reqd`. The `fieldtype` is one of `Select`, `Link`, `Data`, `Small Text`, `Text`, `Int`, `Float`, `Check`, `Date` or
`Datetime`. Hub Core reads them through one shape (`ask_first/types/question.py`). An unknown key or `fieldtype` (`"select"`,
say) is wrong, not ignored: else the server check of the answer would turn off with no word. A `Link` question gives its
DocType as a text in `options`. A wrong question goes to the
Error Log, the Desk's boot carries no questions, and the action stops on the server with a message that names the question.

These are the actions that ask today. Another action asks once its script runs through `askFirst` and its server code
runs inside `asking` (below).

- **The box.** The Desk's boot carries the questions (`frappe.boot.hub_erp_ask_first`). Before the action runs, Hub Core's
  `askFirst` (`public/js/data/ask_first.js`, `hub_erp.data.askFirst`) shows them in one box, titled with the action's label.
  An action with no questions runs at once. Closing the box runs nothing. A required question must have an answer before
  the button runs the action.
- **Options.** `options_method` is a whitelisted method of the company app. The box reads it (through the shared data
  module's `read`, see [Getting data](frappe-ui-pages.md#getting-data)) with one argument, `action`, which the method may
  take or leave out. For a Select it returns the options: a list of texts, or of `{"value": ..., "label": ...}`. For a Link
  it returns the filters of the list, as a dict. A question with no `options_method` uses its own `options`. The method
  checks its own permission: anyone who may run the action calls it.
- **The answers go with the action.** The box's answers go to the action's method as one argument, `answers`
  (`{fieldname: value}`). Each value is plain: a text, a number, a tick or none. A list or a dict as a value stops the
  action with a message.
- **The server checks them again.** The browser is not trusted. Before the action changes anything, `asking(action, answers)`
  (`ask_first/answers.py`) checks each answer against its question. A required question has an answer. A Select answer is
  one of the options. A Link answer is a record of its DocType that the filters keep. A wrong answer stops the action with
  a message. An answer to no declared question is dropped.
- **The handoff: `current_answers(action)`.** While the action runs, `hub_erp.ask_first.answers.current_answers(action)`
  gives the checked answers (`{}` when the action has no questions). It gives None outside the action. The company reads
  them in its own framework `doc_events` handler, so the answer is saved with the document the action makes, in the same
  save. For Print pick sheets, a Delivery Note `before_insert` handler:

```python
# acme_custom/hooks.py
doc_events = {"Delivery Note": {"before_insert": "acme_custom.shipping.packers.set_packer"}}

# acme_custom/shipping/packers.py
from hub_erp.ask_first.answers import current_answers


def set_packer(doc, method=None):
	answers = current_answers("make_pick_sheets")
	if answers:
		doc.acme_packer = answers["packer"]
```

Every app's questions for one action are asked together, in install order. A later app's question with the same
`fieldname` replaces the earlier app's. "Ask first" is only for questions. A check before an action, or a step after it,
is not part of this hook.
