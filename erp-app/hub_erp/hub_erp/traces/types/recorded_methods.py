# License: MIT

from pydantic import StrictStr, TypeAdapter

# An app's `hub_erp_recorded_methods` hook: the API method names, or name prefixes, whose calls are recorded however the
# caller signed in. Hub Core owns the shape. The framework gathers the hook of every app into one list.
RECORDED_METHODS = TypeAdapter(list[StrictStr])
