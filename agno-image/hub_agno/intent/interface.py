"""The intent router's early route on the AgentOS: `POST /workflows/<name>/intent`, next to the workflow's runs.

The channel posts the caller's words while they still speak. The route scores them and starts the lookups the turn
may need; it answers the caller nothing. The run of the same session reuses what it started. The route is an Agno
interface, so Agno's own sign-in guards it with the run route's rule. docs/agno/intent-router.md has the contract.
"""

from agno.os.interfaces.base import BaseInterface
from agno.workflow import Router, Workflow
from fastapi import APIRouter

from hub_agno.intent.router import IntentRouter
from hub_agno.intent.types.intent_request import IntentRequest
from hub_agno.intent.types.intent_score import IntentScore

RUN_SCOPE = "workflows:run"


def router_of(workflow: Workflow) -> IntentRouter | None:
	"""Return the IntentRouter that made the workflow, or None for any other workflow."""
	steps = workflow.steps if isinstance(workflow.steps, list) else []

	if len(steps) != 1 or not isinstance(steps[0], Router):
		return None

	owner = getattr(steps[0].selector, "__self__", None)

	return owner if isinstance(owner, IntentRouter) else None


def intent_interfaces(workflows: list[Workflow]) -> list["IntentInterface"]:
	"""Return the /intent interface of each workflow that `intent_router` made."""
	return [IntentInterface(workflow, router) for workflow in workflows if (router := router_of(workflow))]


class IntentInterface(BaseInterface):
	type = "intent"

	def __init__(self, workflow: Workflow, intent_router: IntentRouter) -> None:
		self.workflow = workflow
		self.intent_router = intent_router
		self.prefix = f"/workflows/{workflow.id}"
		self.tags = ["Intent"]

	def get_router(self, use_async: bool = True, **kwargs: object) -> APIRouter:
		self.router = APIRouter(prefix=self.prefix, tags=self.tags)
		intent_router = self.intent_router

		@self.router.post("/intent", response_model=IntentScore)
		async def intent(body: IntentRequest) -> IntentScore:
			return await intent_router.prefetch(body.session_id, body.text, body.caller)

		return self.router

	def get_scope_mappings(self) -> dict[str, list[str]]:
		"""The run route's rule: `workflows:run`, or `workflows:<name>:run` for this workflow alone."""
		return {f"POST {self.prefix}/intent": [RUN_SCOPE]}
