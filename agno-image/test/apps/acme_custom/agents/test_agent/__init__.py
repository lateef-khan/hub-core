"""The agent test-agent of test/agents.json: the company's model and one tool of the ERP. It is the Ask AI agent."""

from agno.agent import Agent

from hub_agno import company_model, erp_tools

AGENT = Agent(
	id="test-agent",
	name="Test agent",
	model=company_model(),
	tools=[erp_tools(["get_document"])],
)
