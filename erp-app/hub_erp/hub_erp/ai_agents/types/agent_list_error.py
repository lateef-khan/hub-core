# License: MIT

from hub_erp.shared.types.setup_error import SetupError


class AgentListError(SetupError):
	"""An entry of `hub_erp_agents` that the ERP cannot use. The message names the app, the entry and what to change."""
