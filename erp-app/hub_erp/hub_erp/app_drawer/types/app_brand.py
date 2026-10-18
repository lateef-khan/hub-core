# License: MIT

from typing import NamedTuple


class AppBrand(NamedTuple):
	"""The name and icon the app drawer shows for one app."""

	title: str
	# Where the browser loads the icon from: /assets/<app>/<path under the app's public folder>.
	logo: str
