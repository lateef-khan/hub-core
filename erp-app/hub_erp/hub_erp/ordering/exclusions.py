# License: MIT
"""The extension point of the ordering job: a company app can leave parts out of the drafts.

The app lists functions in its `hooks.py`, under `hub_erp_order_exclusions`, as dotted paths:

    hub_erp_order_exclusions = ["my_app.purchasing.leave_out.parts_to_leave_out"]

For each run (one Supplier Group, `job.py`), after the job has worked out which parts are due, it calls each
function once with all of them, not once per part. So a rule that has to look at many records can do it in one
query, and nothing needs a cache. The function takes the list of `OrderPart` and returns the item codes to leave
out (any iterable of strings; a code that is not among the parts is ignored). Several functions add up. The
parts left out are not ordered in this run. The usage job and the Item Reorder rows are not touched.

A function that raises stops the run for that group: the error goes to the Error Log and no draft is made, so a
broken rule never lets a part through that it should have held back.
"""

from collections.abc import Sequence

from hub_erp.ordering.types.order_part import OrderPart
from hub_erp.shared.company_hooks import hook_functions

HOOK = "hub_erp_order_exclusions"


def excluded_item_codes(parts: Sequence[OrderPart]) -> set[str]:
	"""The item codes among `parts` that the company's functions leave out."""
	left_out: set[str] = set()
	for rule in hook_functions(HOOK):
		left_out.update(rule(list(parts)) or ())
	return left_out & {part.item_code for part in parts}
