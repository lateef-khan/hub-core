class CallError(Exception):
	"""A refused call to an MCP server from a workflow step, or an answer of another shape. Its text names the tool and
	never holds a key."""
