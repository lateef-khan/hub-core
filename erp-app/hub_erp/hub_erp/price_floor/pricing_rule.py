# License: MIT
"""The `validate` hook of Pricing Rule: a floor sits on a rule that leaves the price alone.

The floor fields show only while Validate Applied Rule is on (`custom_fields.py`). A floor kept on a rule with it off
would still hold, from a field nobody can see, and the rule would change the price as well, so the save is refused.
"""

import frappe
from frappe import _


def check_floor_rule(doc, method=None) -> None:
	if doc.floor_price_list and not doc.validate_applied_rule:
		frappe.throw(
			_(
				"A Pricing Rule with a Floor Price List needs Validate Applied Rule on: the rule keeps the price, "
				"and the floor holds it from below."
			)
		)
