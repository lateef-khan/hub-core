# License: MIT

from enum import StrEnum


class FailureCode(StrEnum):
	"""Why a provider gave no status. The card and an AI agent read it; the message beside it is for a person."""

	NOT_FOUND = "not_found"
	UNAVAILABLE = "unavailable"
	REFUSED_KEY = "refused_key"
	# The provider's account cannot track this carrier (no carrier account, no payment).
	NOT_SET_UP = "not_set_up"
	RATE_LIMITED = "rate_limited"
	BAD_ANSWER = "bad_answer"
