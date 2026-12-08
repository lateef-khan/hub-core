class AiJobError(Exception):
	"""An AI call from a place that is not a background job, from a job with no row in AI Job Settings, or on a site
	not connected to Agno. The message is for a log."""
