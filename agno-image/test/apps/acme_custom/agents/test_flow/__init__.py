"""The workflow test-flow of test/agents.json, which the ERP runs by its name: one step, an inner agent with one tool
of the ERP. The inner agent is not served alone, and its ERP tools send the key of test-flow."""

from agno.agent import Agent
from agno.workflow import HumanReview, Step, Workflow

from hub_agno import company_model, erp_tools

asker = Agent(id="asker", name="Asker", model=company_model(), tools=[erp_tools(["get_document"])])
WORKFLOW = Workflow(
	id="test-flow",
	steps=[Step(name="ask", agent=asker, max_retries=0, human_review=HumanReview(on_error="fail"))],
)
