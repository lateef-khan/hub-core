# License: MIT
"""Job events: each background job run, and the items a job records with `job_item`, in the framework's monitor
log, turned into OpenTelemetry spans by `convert` (docs/erp-app/job-events.md)."""

from hub_erp.job_events.items import job_item

__all__ = ["job_item"]
