# License: MIT
"""Hub Core's condition helpers (`helpers.py`) in every Workflow transition's Condition and evaluated Update Value.

Frappe builds the names a Workflow condition may use in one function, `frappe.model.workflow.get_workflow_safe_globals`,
and has no hook to add to them. Every caller looks the function up in its module when it runs: the transition check
(`is_transition_condition_satisfied`, which `get_transitions`, `apply_workflow`, the save check and Workflow Action
use), the Update Value (`evaluate_workflow_value`) and the web list (`www/list.py`). So `install()` wraps it there,
once per process, and hooks.py runs `install()` before every web request and every background job, as for
`shop/group_stock.py`. Frappe's own names stay as they are; a name Frappe gives too is not replaced.

The live test `__tests__/test_live_workflow_conditions.py` asks Frappe's real `get_transitions`, so a Frappe update that
renames the function or stops calling it fails there instead of turning each helper into an error.
"""

import functools

import frappe.model.workflow as frappe_workflow

from hub_erp.conditions.helpers import HELPERS

_MARK = "_hub_erp_condition_helpers"


def install() -> None:
	original = frappe_workflow.get_workflow_safe_globals
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def with_helpers():
		names = original()
		for name, helper in HELPERS.items():
			names.setdefault(name, helper)
		return names

	setattr(with_helpers, _MARK, True)
	frappe_workflow.get_workflow_safe_globals = with_helpers
