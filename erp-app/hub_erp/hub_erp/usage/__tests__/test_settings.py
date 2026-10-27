# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usage import settings as module


@pytest.mark.parametrize(
	("stored", "from_usage"),
	[
		("From usage", True),
		("ERPNext default", False),
		# A site where nobody has saved the mode yet gets the default, ERPNext's own reorder.
		(None, False),
	],
)
def test_only_the_from_usage_mode_makes_the_job_write_the_reorder_rows(stored, from_usage):
	buying_settings = SimpleNamespace(
		usage_days=180,
		cover_days=30,
		safety_days=0,
		add_lead_time_demand=0,
		usage_stock_entry_types=[],
		stock_warehouse=None,
		reorder_mode=stored,
	)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_single.return_value = buying_settings
		assert module.read_usage_settings().reorder_from_usage is from_usage
