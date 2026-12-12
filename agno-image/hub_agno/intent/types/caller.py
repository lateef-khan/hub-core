from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Caller(BaseModel):
	"""Who asks, from the run's session_state `caller`. The channel that signed in sends it, never a person.

	A transfer with no other department goes back to `queue`, the queue the caller already picked (a phone line's
	menu, a chat inbox's team), and only with no queue to the folder's `transfer_default`.
	"""

	model_config = ConfigDict(extra="forbid", frozen=True)

	channel: Literal["voice", "text"] = "text"
	audience: Literal["customer", "staff"] = "customer"
	roles: tuple[str, ...] = ()
	phone: str | None = None
	labels: dict[str, str] = Field(
		default_factory=dict, description="which articles and facts are for this caller, set by the channel"
	)
	queue: str | None = None

	@classmethod
	def from_state(cls, state: dict[str, Any] | None) -> "Caller":
		return cls.model_validate((state or {}).get("caller") or {})
