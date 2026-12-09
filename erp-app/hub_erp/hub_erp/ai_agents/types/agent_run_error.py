# License: MIT


class AgentRunError(Exception):
	"""A run the ERP refuses before it reaches Agno: an agent with no record, turned off, not listed, on Open WebUI,
	or a site not connected to Agno; or an items run whose answer has the wrong shape. The message is for a log."""
