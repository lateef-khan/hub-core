# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
	"""The company's name, logo and main color (brand/brand.env, brand/logos/)."""

	name: str
	logo_file_name: str
	# Where the logo is on the machine that runs setup. The site setup script copies it into the container.
	logo_path: str
	# The one main color of the Desk theme and the sign-in page, #RRGGBB. Empty: the framework's own look stays.
	color: str = ""
