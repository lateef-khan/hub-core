# License: MIT

from pydantic import StrictStr, TypeAdapter

# An app's `hub_erp_span_attributes` hook (or its old name, `hub_erp_job_span_attributes`): a span name to the attribute keys a span of that name may carry.
# Hub Core owns the shape. The framework gathers the hook of every app into one dict of lists.
SPAN_ATTRIBUTES_HOOK = TypeAdapter(dict[StrictStr, list[StrictStr]])
