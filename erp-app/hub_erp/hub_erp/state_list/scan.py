# License: MIT
"""A warning only: finds a Data field whose name looks like a state or province and that is neither on the list of state
boxes (`fields.py`) nor on `NOT_STATES`. The live test (`__tests__/test_live_state_boxes.py`) runs it on every DocType's
meta, standard and custom fields, so a box that a new app or a custom field adds is not forgotten. It never turns a box
into a drop-down: only the list does that.

A name looks like a state or province when it is `state`, `province` or `region`, or ends in `_state`, `_province` or
`_region` (`billing_state`, `custom_province`).
"""

import re
from collections.abc import Iterable

STATE_NAME = re.compile(r"^(?:.+_)?(?:state|province|region)$")

# (DocType, field) that look like a state and are not a place, with why.
NOT_STATES = {
	("Token Cache", "state"): "the OAuth state of a sign-in, not a place",
	("Workflow Action", "workflow_state"): "the name of a Workflow's state, not a place",
}


def forgotten(
	data_fields: Iterable[tuple[str, str]], listed: dict[str, dict[str, str]]
) -> list[tuple[str, str]]:
	"""Each `(DocType, field)` of `data_fields` (Data fields only) that looks like a state and is neither listed nor skipped."""
	return sorted(
		(doctype, field)
		for doctype, field in data_fields
		if STATE_NAME.match(field)
		and field not in listed.get(doctype, {})
		and (doctype, field) not in NOT_STATES
	)
