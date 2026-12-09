# Ask first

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
  module's `read`, see [Getting data](frappe-ui-pages/getting-data.md#getting-data)) with one argument, `action`, which the method may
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
