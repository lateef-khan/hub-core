# License: MIT


class PiApplyError(Exception):
	"""A PI cannot be applied to its Purchase Order.

	The message is for the person who pressed Apply, so it says what to change.
	"""
