class MethodError(Exception):
	"""An ERP method failed, could not be reached, or answered something other than a JSON object. The agent takes the
	turn."""
