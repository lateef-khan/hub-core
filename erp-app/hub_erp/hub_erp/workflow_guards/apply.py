# License: MIT
"""Sets up the Workflow guards on every install and migrate (`hooks.py`): the two boxes on Workflow."""

from hub_erp.workflow_guards.custom_fields import apply_custom_fields


def apply_workflow_guards() -> None:
	"""The `after_install` and `after_migrate` hook of hub_erp."""
	apply_custom_fields()
