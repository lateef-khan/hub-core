# License: MIT
"""Checks, on a real ERP site, that the ERP runs an agent of `hub_erp_agents` by its name on a real AgentOS, keeps the
last run on its AI Agent record, and refuses it once it is turned off (docs/agno/erp-jobs.md).

The AgentOS is the client tests' lab (`external_api/agno/__tests__/lab_agent_os.py`), signed in with the site's own
key. It needs Agno's `os` and `openai` extras, which the ERP image does not have. On a bench or a test site
(`erp-app/test-site/test-site.sh`):

    env/bin/pip install 'agno[os,openai]==3.3.0'
    bench --site <site> run-tests --module hub_erp.ai_agents.__tests__.test_live_agent_call

The runner commits after each run, so what the tests make is committed and deleted again.
"""

import importlib.util
import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

if not importlib.util.find_spec("uvicorn"):
	raise unittest.SkipTest("needs Agno's os and openai extras: env/bin/pip install 'agno[os,openai]==3.3.0'")

import tempfile
from pathlib import Path
from types import SimpleNamespace

from frappe.tests import IntegrationTestCase

from hub_erp.ai_agents import runs
from hub_erp.ai_agents.agent_users import ensure_agent_users
from hub_erp.ai_agents.identity import role_of, user_of
from hub_erp.ai_agents.run_checks import URL_KEY
from hub_erp.ai_agents.run_note import site_key
from hub_erp.ai_agents.types.agent_run_error import AgentRunError
from hub_erp.external_api.agno import client
from hub_erp.external_api.agno.__tests__.lab_agent_os import LabAgentOS
from hub_erp.shared.ensure_document import ensure_document

AGENT = "echo"
ERROR_TITLE = f"AI agent {AGENT}"


class TestAgentCallLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.folder = tempfile.TemporaryDirectory()
		cls.lab = LabAgentOS(Path(cls.folder.name), site_key())
		cls.site_url = frappe.local.conf.get(URL_KEY)
		cls.poll_seconds = client.POLL_SECONDS
		ensure_agent_users({AGENT: None})
		ensure_document(
			"AI Agent",
			AGENT,
			{
				"agent_name": AGENT,
				"title": AGENT,
				"service": "Agno",
				"kind": "Workflow",
				"app": "hub_erp",
				"module": "hub_erp.agents.echo",
				"items": 1,
				"user": user_of(AGENT),
				"role": role_of(AGENT),
				"enabled": 1,
				"listed": 1,
				"runs_on": "Agno",
			},
		)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.local.job = None
		frappe.local.conf[URL_KEY] = cls.site_url
		client.POLL_SECONDS = cls.poll_seconds
		frappe.delete_doc_if_exists("AI Agent", AGENT, force=True)
		frappe.delete_doc_if_exists("User", user_of(AGENT), force=True)
		frappe.delete_doc_if_exists("Role", role_of(AGENT), force=True)
		frappe.db.delete("Error Log", {"method": ERROR_TITLE})
		frappe.db.commit()
		cls.lab.close()
		cls.folder.cleanup()
		super().tearDownClass()

	def setUp(self):
		frappe.local.job = SimpleNamespace(method=runs.__name__ + ".run_scheduled")
		frappe.local.conf[URL_KEY] = self.lab.url
		client.POLL_SECONDS = 0.2

	def test_a_scheduled_run_runs_each_item_and_the_record_shows_the_last_run(self):
		runs.run_scheduled(AGENT)

		record = frappe.db.get_value(
			"AI Agent", AGENT, ["last_outcome", "last_error", "last_run_id", "last_run"], as_dict=True
		)
		self.assertEqual(record.last_outcome, "Completed")
		self.assertFalse(record.last_error)
		self.assertTrue(record.last_run_id and record.last_run)
		self.assertEqual(frappe.db.count("Error Log", {"method": ERROR_TITLE}), 1)

	def test_an_agent_turned_off_on_its_record_is_refused_and_its_user_is_off(self):
		doc = frappe.get_doc("AI Agent", AGENT)
		doc.enabled = 0
		doc.save()

		try:
			with self.assertRaisesRegex(AgentRunError, "echo is turned off"):
				runs.call_agent(AGENT, "{}")

			self.assertEqual(frappe.db.get_value("User", user_of(AGENT), "enabled"), 0)
		finally:
			doc.enabled = 1
			doc.save()
			frappe.db.commit()
