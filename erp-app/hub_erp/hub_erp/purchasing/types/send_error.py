# License: MIT


class SendError(Exception):
	"""A Purchase Order cannot be sent to its supplier, or the Excel cannot be built.

	The message is for the person who pressed the button, so it says what to change.
	"""
