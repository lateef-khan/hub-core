"""The method the stack's own programs send their spans to, through the ERP app's Alloy (docs/erp-app/traces-outside.md).

Alloy posts each batch as an OTLP/HTTP JSON `ExportTraceServiceRequest`, signed in as the trace sender (sender.py). The
request is checked (types/otlp_request.py) and cleaned by privacy.py's rules before anything is written, so a raw span
never reaches a disk. It is then one line of the site's log (outside_log.py), which the nightly job ships. The answers
follow OTLP/HTTP (https://opentelemetry.io/docs/specs/otlp/#failures-1): Alloy sends a batch again after a 429 or a 503,
and drops it after any other refusal.
"""

import json

import frappe
from frappe import _
from pydantic import ValidationError

from hub_erp.traces import outside_log, privacy
from hub_erp.traces.convert import SCOPE, otlp_attributes
from hub_erp.traces.sender import SENDER_ROLE
from hub_erp.traces.types.otlp_request import OtlpRequest, Scope, Span, as_dict

MAX_BYTES = 8 * 1024 * 1024


class TooLarge(Exception):
	"""A request past `MAX_BYTES`."""

	http_status_code = 413


@frappe.whitelist(methods=["POST"])
def receive() -> None:
	"""Takes one OTLP JSON request of spans from the ERP app's Alloy. Only the trace sender's role may call it."""
	frappe.only_for(SENDER_ROLE)

	body = frappe.request.get_data()
	if len(body) > MAX_BYTES:
		frappe.throw(_("A trace request may hold at most 8 MB."), TooLarge)

	try:
		request = OtlpRequest.model_validate_json(body)
	except ValidationError:
		frappe.throw(_("The body is not an OTLP JSON trace request."), frappe.ValidationError)

	cleaned = clean(request, privacy.allow_list())
	if not cleaned["resourceSpans"]:
		return

	try:
		outside_log.append(frappe.local.site, json.dumps(cleaned, separators=(",", ":")))
	except outside_log.LogFull:
		frappe.throw(
			_("The site's trace log is full. Send the spans again later."), frappe.ServiceUnavailableError
		)


def clean(request: OtlpRequest, allowed: dict[str, frozenset[str]]) -> dict:
	"""The request as OTLP JSON, with only what privacy.py's rules for outside spans keep. A resource or a scope with no
	span is left out."""
	resource_spans = []

	for resource in request.resource_spans:
		scopes = [
			{"scope": _scope(scope.scope), "spans": [_span(span, allowed) for span in scope.spans]}
			for scope in resource.scope_spans
			if scope.spans
		]
		if scopes:
			attributes = privacy.clean_resource(as_dict(resource.resource.attributes))
			resource_spans.append(
				{"resource": {"attributes": otlp_attributes(attributes)}, "scopeSpans": scopes}
			)

	return {"resourceSpans": resource_spans}


def _scope(scope: Scope) -> dict:
	name = privacy.clean_value(scope.name) or ""
	if name == SCOPE:
		name = ""
	return {"name": name, "version": privacy.clean_value(scope.version) or ""}


def _span(span: Span, allowed: dict[str, frozenset[str]]) -> dict:
	name = privacy.span_name(span.name)
	cleaned = {"traceId": span.trace_id, "spanId": span.span_id}
	if span.parent_span_id:
		cleaned["parentSpanId"] = span.parent_span_id

	cleaned.update(
		{
			"name": name,
			"kind": span.kind,
			"startTimeUnixNano": str(span.start_time_unix_nano),
			"endTimeUnixNano": str(span.end_time_unix_nano),
			"attributes": otlp_attributes(privacy.clean_outside(name, as_dict(span.attributes), allowed)),
			"status": {"code": span.status.code} if span.status.code else {},
		}
	)

	events = []
	for event in span.events:
		kept = privacy.clean_event(event.name, as_dict(event.attributes))
		if kept is not None:
			events.append(
				{
					"timeUnixNano": str(event.time_unix_nano),
					"name": event.name,
					"attributes": otlp_attributes(kept),
				}
			)
	if events:
		cleaned["events"] = events

	if span.links:
		cleaned["links"] = [{"traceId": link.trace_id, "spanId": link.span_id} for link in span.links]

	return cleaned
