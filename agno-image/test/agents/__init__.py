"""The company agents of test/test.sh: one agent with the company's model and one tool of the ERP, as a company
writes it in agno/agents/. It is the company's Ask AI agent too, and the one step of the workflow test-flow, which an
ERP job runs by its id.
"""

from agno.agent import Agent
from agno.workflow import HumanReview, Step, Workflow

from hub_agno import company_model, erp_tools

test_agent = Agent(
	id="test-agent",
	name="Test agent",
	model=company_model(),
	tools=[erp_tools(["get_document"])],
)
test_flow = Workflow(
	id="test-flow",
	steps=[Step(name="ask", agent=test_agent, max_retries=0, human_review=HumanReview(on_error="fail"))],
)
AGENTS = [test_agent]
WORKFLOWS = [test_flow]
ASK_AI = test_agent
