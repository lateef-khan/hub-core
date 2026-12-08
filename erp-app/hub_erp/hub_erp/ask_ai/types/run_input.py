# License: MIT
from pydantic import BaseModel, ConfigDict, Field


class RunInput(BaseModel):
	"""The AG-UI run the Ask AI chat posts (https://docs.ag-ui.com/concepts/agents, `RunAgentInput`).

	AG-UI owns the shape, so a field this model does not name is passed on to Agno as it came.
	"""

	model_config = ConfigDict(extra="allow", populate_by_name=True)

	thread_id: str = Field(alias="threadId", min_length=1)
	messages: list[dict]

	def for_agno(self, person: str, run_id: str) -> dict:
		"""Return the body for Agno, with the person, the run id and the tools the route sets.

		The browser's run id and user id are never used: two threads with one run id lose a paused run in Agno, and the
		person comes from the Desk session. The chat sends no tool of its own to the agent.
		"""
		body = self.model_dump(by_alias=True)
		body.update(runId=run_id, tools=[], forwardedProps={"user_id": person})

		return body
