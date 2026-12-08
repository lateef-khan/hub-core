"""The company agents of test/test.sh: one agent with the company's model and one tool of the ERP, as a company
writes it in agno/agents/. It is the company's Ask AI agent too.
"""

from agno.agent import Agent

from hub_agno import company_model, erp_tools

test_agent = Agent(
	id="test-agent",
	name="Test agent",
	model=company_model(),
	tools=[erp_tools(["get_document"])],
)
AGENTS = [test_agent]
ASK_AI = test_agent
