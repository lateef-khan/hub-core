from pydantic import BaseModel, ConfigDict, Field

from hub_agno.intent.types.caller import Caller

TEXT_LIMIT = 4000


class IntentRequest(BaseModel):
	"""The body of `POST /workflows/<name>/intent`: the caller's words so far, while they still speak.

	`session_id` is the session id the channel runs the workflow with (the call or the chat), so the run reuses what
	these words started. `caller` is the same caller the run sends in its `session_state`.
	"""

	model_config = ConfigDict(extra="forbid")

	session_id: str = Field(min_length=1, max_length=255)
	text: str = Field(max_length=TEXT_LIMIT)
	caller: Caller = Field(default_factory=Caller)
