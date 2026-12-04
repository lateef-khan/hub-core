# License: MIT

from datetime import UTC, datetime

from pydantic import (
	BaseModel,
	ConfigDict,
	Field,
	StrictBool,
	StrictFloat,
	StrictInt,
	StrictStr,
	field_validator,
)


class MonitorJob(BaseModel):
	"""The `job` of a monitor line. The framework owns the shape, so unknown fields are ignored."""

	method: str = ""
	scheduled: bool = False
	# Microseconds in the queue before the job started.
	wait: int = 0


class MonitorRequest(BaseModel):
	"""The `request` of a monitor line. The framework owns the shape, so unknown fields are ignored: the caller's IP
	address (`ip`) and the rate limiter's counters are dropped here and never reach a span."""

	method: str = ""
	# The path only: the framework never keeps the query string.
	path: str = ""
	status_code: int | None = None
	# The answer's Content-Length, in bytes.
	response_length: int | None = None


class MonitorItem(BaseModel):
	"""One item `record_item` added to the line (items.py). An item the line was written during has no end yet."""

	name: str
	start: int
	end: int | None = None
	status: str = ""
	attributes: dict[str, StrictBool | StrictInt | StrictFloat | StrictStr] = Field(default_factory=dict)


class MonitorLine(BaseModel):
	"""One line of the framework's `logs/monitor.json.log`: a request or a background job run."""

	model_config = ConfigDict(extra="ignore")

	transaction_type: str
	uuid: str
	site: str = ""
	timestamp: datetime
	# Microseconds the run took.
	duration: int = 0
	job: MonitorJob | None = None
	request: MonitorRequest | None = None
	# The class name of the error, set by the framework when a job raised, or when a request failed with a 5xx.
	exception: str | None = None
	# How the caller of a request signed in (calls.py, `note_auth`).
	hub_core_auth: str | None = None
	hub_core_items: list[MonitorItem] = Field(default_factory=list)

	@field_validator("timestamp", mode="before")
	@classmethod
	def _utc(cls, value: object) -> object:
		"""The framework's monitor writes a UTC time as `str` of a datetime (v16.54.0:
		`2026-12-02 22:00:00.250000+00:00`, no fraction when it is 0) or, in newer versions, with no offset. A time with
		no offset is UTC."""
		if isinstance(value, str):
			moment = datetime.fromisoformat(value)
			return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
		return value
