# License: MIT
"""One AI agent the ERP knows (docs/erp-app/ai-agents.md). Setup and migrate write the record from the company apps'
`hub_erp_agents` and `agents.yaml` (`ai_agents/agent_records.py`); an admin sets only Enabled, Paused, Runs On,
Effort and the Ask AI roles."""

from frappe.model.document import Document

from hub_erp.ai_agents.agent_records import turn_user


class AIAgent(Document):
	def on_update(self):
		turn_user(self.user, self.enabled)
