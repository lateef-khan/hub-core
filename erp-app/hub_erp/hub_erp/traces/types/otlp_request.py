import re
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, StrictStr
from pydantic.alias_generators import to_camel

TRACE_ID = re.compile(r"[0-9a-fA-F]{32}", re.ASCII)
SPAN_ID = re.compile(r"[0-9a-fA-F]{16}", re.ASCII)
DIGITS = re.compile(r"\d{1,20}", re.ASCII)
TIME_END = 2**63 - 1


def _id(form: re.Pattern) -> BeforeValidator:
	def check(value: object) -> str:
		if not isinstance(value, str) or not form.fullmatch(value):
			raise ValueError("an id is a hex text of its length")
		return value.lower()

	return BeforeValidator(check)


def _optional_span_id(value: object) -> str:
	"""A root span has no parent: the key is missing or empty."""
	if value is None or value == "":
		return ""
	if not isinstance(value, str) or not SPAN_ID.fullmatch(value):
		raise ValueError("a parent span id is empty or a hex text of 16 digits")
	return value.lower()


def _unix_nano(value: object) -> int:
	"""OTLP JSON writes a 64-bit integer as a text of digits; a number is taken too. The DuckDB flattens
	keep it as a signed 64-bit TIMESTAMP_NS, so a time from TIME_END on is refused."""
	if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < TIME_END:
		return value
	if isinstance(value, str) and DIGITS.fullmatch(value) and int(value) < TIME_END:
		return int(value)
	raise ValueError("a time is a count of nanoseconds since 1970")


def _int64(value: object) -> int | None:
	if isinstance(value, int) and not isinstance(value, bool):
		return value
	if isinstance(value, str) and re.fullmatch(r"-?\d{1,19}", value, re.ASCII):
		return int(value)
	raise ValueError("an intValue is a 64-bit integer")


def _double(value: object) -> float | None:
	"""OTLP JSON writes NaN and the infinities as texts. They are no measure a person reads, so they are dropped."""
	if isinstance(value, int | float) and not isinstance(value, bool):
		return float(value)
	if isinstance(value, str):
		return None
	raise ValueError("a doubleValue is a number")


TraceId = Annotated[str, _id(TRACE_ID)]
SpanId = Annotated[str, _id(SPAN_ID)]
ParentSpanId = Annotated[str, BeforeValidator(_optional_span_id)]
UnixNano = Annotated[int, BeforeValidator(_unix_nano)]


class _Otlp(BaseModel):
	model_config = ConfigDict(extra="ignore", alias_generator=to_camel)


class AnyValue(_Otlp):
	"""An attribute's value. An array, a map or bytes has none of these fields, so it gives None."""

	string_value: StrictStr | None = None
	bool_value: StrictBool | None = None
	int_value: Annotated[int | None, BeforeValidator(_int64)] = None
	double_value: Annotated[float | None, BeforeValidator(_double)] = None

	def python(self) -> str | bool | int | float | None:
		for value in (self.string_value, self.bool_value, self.int_value, self.double_value):
			if value is not None:
				return value
		return None


class KeyValue(_Otlp):
	key: StrictStr
	value: AnyValue = Field(default_factory=AnyValue)


def as_dict(attributes: list[KeyValue]) -> dict[str, object]:
	"""The attributes as a dict of plain values. A key given twice keeps its last value."""
	return {attribute.key: attribute.value.python() for attribute in attributes}


class Event(_Otlp):
	time_unix_nano: UnixNano = 0
	name: StrictStr = ""
	attributes: list[KeyValue] = Field(default_factory=list)


class Link(_Otlp):
	trace_id: TraceId
	span_id: SpanId


class Status(_Otlp):
	code: int = Field(default=0, ge=0, le=2)


class Span(_Otlp):
	trace_id: TraceId
	span_id: SpanId
	parent_span_id: ParentSpanId = ""
	name: StrictStr = ""
	kind: int = Field(default=0, ge=0, le=5)
	start_time_unix_nano: UnixNano
	end_time_unix_nano: UnixNano
	attributes: list[KeyValue] = Field(default_factory=list)
	events: list[Event] = Field(default_factory=list)
	links: list[Link] = Field(default_factory=list)
	status: Status = Field(default_factory=Status)


class Scope(_Otlp):
	name: StrictStr = ""
	version: StrictStr = ""


class ScopeSpans(_Otlp):
	scope: Scope = Field(default_factory=Scope)
	spans: list[Span] = Field(default_factory=list)


class Resource(_Otlp):
	attributes: list[KeyValue] = Field(default_factory=list)


class ResourceSpans(_Otlp):
	resource: Resource = Field(default_factory=Resource)
	scope_spans: list[ScopeSpans] = Field(default_factory=list)


class OtlpRequest(_Otlp):
	"""An OTLP/HTTP `ExportTraceServiceRequest` in the OTLP JSON encoding, as a collector posts it
	(https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding): hex ids, 64-bit integers as texts, enums as
	integers, and lowerCamelCase field names."""

	resource_spans: list[ResourceSpans] = Field(default_factory=list)
