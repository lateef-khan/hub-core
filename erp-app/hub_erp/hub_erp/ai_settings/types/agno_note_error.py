class AgnoNoteError(Exception):
	"""A note that Agno's key did not sign, that was changed, ran out, or is for another reader.

	The message is for a log. It never holds the note.
	"""
