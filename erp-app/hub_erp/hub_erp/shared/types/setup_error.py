# License: MIT


class SetupError(Exception):
	"""A setting is missing or wrong, or the site is in a state setup cannot fix.

	The message is for the person running setup, so it says what to change.
	"""
