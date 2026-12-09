# License: MIT
"""The Open WebUI or Agno switch on each AI Agent record (docs/agno/erp-jobs.md)."""

from unittest import mock

import pytest

from hub_erp.ai_agents import switch


@pytest.mark.parametrize(
	("runs_on", "agno"),
	[
		pytest.param("Agno", True, id="agno"),
		pytest.param("Open WebUI", False, id="open webui"),
		pytest.param(None, False, id="no record"),
	],
)
def test_a_company_job_takes_the_path_its_agents_record_says(runs_on, agno):
	with mock.patch.object(switch, "frappe") as frappe:
		frappe.db.get_value.side_effect = lambda doctype, name, field: (
			runs_on if (doctype, name, field) == ("AI Agent", "mail-drafter", "runs_on") else None
		)

		assert switch.uses_agno("mail-drafter") is agno
