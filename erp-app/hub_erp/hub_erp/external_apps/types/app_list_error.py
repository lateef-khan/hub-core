# License: MIT

from hub_erp.shared.types.setup_error import SetupError


class AppListError(SetupError):
	"""The list of external apps is not one the drawer can use."""
