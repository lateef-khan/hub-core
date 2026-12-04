# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
	"""The company's name, logo and theme (brand/brand.env, brand/logos/)."""

	name: str
	logo_file_name: str
	# Where the logo is on the machine that runs setup. The site setup script copies it into the container.
	logo_path: str
	# The theme of the Desk and the sign-in page: a Radix Colors accent scale and gray scale (branding/radix.py). Both
	# empty: Website Settings' Accent and Gray are left as they are.
	accent: str = ""
	gray: str = ""
