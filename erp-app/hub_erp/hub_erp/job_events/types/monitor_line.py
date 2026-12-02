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

# The framework's monitor writes its times in this form, always UTC (frappe/monitor.py, MONITOR_TIMESTAMP_FORMAT).
MONITOR_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S.%f"


class MonitorJob(BaseModel):
	"""The `job` of a monitor line. The framework owns the shape, so unknown fields are ignored."""

	method: str = ""
	scheduled: bool = False
	# Microseconds in the queue before the job started.
	wait: int = 0


class MonitorItem(BaseModel):
	"""One item `job_item` added to the line (items.py). An item the line was written during has no end yet."""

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
	# The class name of the job's error, set by the framework when the job raised.
	exception: str | None = None
	hub_core_items: list[MonitorItem] = Field(default_factory=list)
	hub_core_items_dropped: int = 0

	@field_validator("timestamp", mode="before")
	@classmethod
	def _utc(cls, value: object) -> object:
		if isinstance(value, str):
			return datetime.strptime(value, MONITOR_TIMESTAMP_FORMAT).replace(tzinfo=UTC)
		return value
