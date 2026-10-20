# License: MIT

from unittest import mock

import pytest

from hub_erp.hub_erp.report.parts_explorer import parts_explorer as module


@pytest.mark.parametrize(
	("cmd", "on_demand"),
	[
		("frappe.desk.query_report.run", True),
		("frappe.desk.query_report.export_query", False),
		(None, False),  # an Auto Email or a background job: no request
	],
)
def test_only_the_report_page_gets_loading_rows(cmd, on_demand):
	with (
		mock.patch.object(module, "rows") as rows,
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "report_columns", return_value=[]),
		mock.patch.object(module.filter_bar, "extra_filters", return_value=[]),
		mock.patch.object(module, "resolve_warehouse", return_value=None),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.form_dict.get.return_value = cmd
		rows.ROW_LIMIT = 2000
		rows.build.return_value = []
		module.execute({"bom": "BOM-M-001"})
	assert rows.build.call_args.kwargs == {"on_demand": on_demand}
