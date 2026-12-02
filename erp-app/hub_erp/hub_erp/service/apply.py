# License: MIT
"""The service side of a site's setup, in two parts that run in two places.

`apply_service_fields` makes the custom fields. It needs no record of the ERP's setup wizard, so `after_install` and
`after_migrate` run it (`hooks.py`). The indexes the service's searches read are made by `search/indexes.py`.

`seed_service` makes the starting data: the defaults, the RMA Types, the Resolution Types, the root Issue Type, the dealer
group, the contractor setup and the rights on a claim's Coverage Override. Some of it hangs under what the wizard
makes (the root Customer Group, the root Supplier Group, the Item Group "Services"), and the rights need roles that
are made with the site's setup. `after_install` runs before the wizard on a new site. So site setup runs it once, right after the wizard and before the company app's steps (`site_setup/run.py`). `after_migrate` runs it too, so
a site gets the seeds a newer version of this app adds; it changes nothing when they are all there.

Both do nothing on a site without the ERP: Item, Sales Invoice, Support Settings, Company, Issue, Warranty Claim,
Shipment and Purchase Receipt are the ERP's.
"""

import frappe

from hub_erp.access.override_rights import apply_override_rights
from hub_erp.maps.map_view import seed_row
from hub_erp.service.billing_custom_fields import apply_billing_custom_fields
from hub_erp.service.case_issue_types import apply_case_issue_types
from hub_erp.service.contractors.custom_fields import apply_contractor_fields
from hub_erp.service.contractors.dispatcher_rule import apply_dispatcher_rule
from hub_erp.service.contractors.offer_notification import apply_offer_notifications
from hub_erp.service.contractors.review_notification import apply_review_notifications
from hub_erp.service.contractors.seeds import seed_contractor_setup
from hub_erp.service.custom_fields import apply_custom_fields
from hub_erp.service.dealers.custom_fields import apply_dealer_fields
from hub_erp.service.dealers.seeds import seed_dealer_group
from hub_erp.service.issue_type_tree import apply_issue_type_tree, seed_issue_type_root
from hub_erp.service.offer_rules.rule_type import apply_offer_rule_fields
from hub_erp.service.resolution_types import seed_resolution_types
from hub_erp.service.rma.custom_fields import apply_rma_custom_fields
from hub_erp.service.rma.seeds import seed_types
from hub_erp.service.settings import apply_defaults

ERPNEXT_APP = "erpnext"


def apply_service_fields() -> None:
	"""The `after_install` and `after_migrate` hook for the service fields. Makes them and returns nothing."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return

	apply_custom_fields()
	# After the field that replaces it, which `apply_custom_fields` makes.
	apply_case_issue_types()
	# After the tree fields it needs, which `apply_custom_fields` makes.
	apply_issue_type_tree()
	apply_rma_custom_fields()
	apply_billing_custom_fields()
	apply_dealer_fields()
	# The contractors' fields on an offer rule go after the rule's own.
	apply_offer_rule_fields()
	apply_contractor_fields()


def seed_service() -> list[str]:
	"""Site setup runs this after the wizard, and the `after_migrate` hook runs it again. Returns the defaults, the RMA
	Types, the Resolution Types, the root Issue Type, the dealer group, the contractor settings, the offer and review
	Notifications, the dispatcher Assignment Rule, the Task row of Map Settings and the roles given rights on a claim's Coverage Override it
	wrote; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []

	return (
		apply_defaults()
		+ seed_types()
		+ seed_resolution_types()
		+ seed_issue_type_root()
		+ seed_dealer_group()
		+ seed_contractor_setup()
		+ apply_offer_notifications()
		+ apply_review_notifications()
		+ apply_dispatcher_rule()
		# The framework's Map view of visits, at each visit's Service Address (maps/).
		+ seed_row("Task", "service_address", "subject")
		+ [f"Coverage Override rights of {role}" for role in apply_override_rights()]
	)
