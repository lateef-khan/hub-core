# License: MIT


class RunNoteError(Exception):
	"""A run note that was changed, ran out, names another agent or is of a kind this request may not carry.

	The message is for a log. It never holds the note.
	"""
