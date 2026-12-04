# License: MIT
"""Traces: each background job run, and the items a job records with `record_item`, in the framework's monitor
log, turned into OpenTelemetry spans by `convert` (docs/erp-app/traces.md)."""

from hub_erp.traces.items import job_item, record_item

__all__ = ["job_item", "record_item"]
