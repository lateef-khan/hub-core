# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
	"""The company's name and logo (brand/brand.env, brand/logos/)."""

	name: str
	logo_file_name: str
	# Where the logo is on the machine that runs setup. The site setup script copies it into the container.
	logo_path: str
