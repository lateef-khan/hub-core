# License: MIT
"""The start date of a unit's coverage, and the hook a company app uses to change it.

The setting "Warranty Starts On" (`settings.py`) says which document makes the standard coverage, and the
document's posting date is the default start. A company app that starts the coverage some other day names a
function under `hub_erp_warranty_start_date` in its `hooks.py`. The last installed app's function is called:

	def warranty_start_date(*, serial_no, item_code, kind, voucher_doctype, voucher_name, default, **_):
		return a date, or None to keep `default`

`kind` is "standard" (the Item's own warranty), "plan" (a sold plan) or "move" (a replacement unit that
takes over the coverage of the unit it replaces; a start date other than `default`, the old start, makes
the new unit's coverage start again from that date instead of keeping the old end dates).
"""

from datetime import date

from frappe.utils import getdate

from hub_erp.shared.company_hooks import hook_functions

HOOK_KEY = "hub_erp_warranty_start_date"
STANDARD = "standard"
PLAN = "plan"
MOVE = "move"


def start_date_for(
	*,
	serial_no: str,
	item_code: str,
	kind: str,
	voucher_doctype: str | None,
	voucher_name: str | None,
	default: date,
) -> date:
	"""The day the coverage of `serial_no` starts: the company's hook answer, else `default`."""
	functions = hook_functions(HOOK_KEY)
	if not functions:
		return default
	chosen = functions[-1](
		serial_no=serial_no,
		item_code=item_code,
		kind=kind,
		voucher_doctype=voucher_doctype,
		voucher_name=voucher_name,
		default=default,
	)
	return getdate(chosen) if chosen else default
