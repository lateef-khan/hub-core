"""The company agents of test/test.sh: one agent with the company's model and one tool of the ERP, as a company
writes it in agno/agents/.
"""

from agno.agent import Agent

from hub_agno import company_model, erp_tools

AGENTS = [
	Agent(
		id="test-agent",
		name="Test agent",
		model=company_model(),
		tools=[erp_tools(["get_document"])],
	)
]
