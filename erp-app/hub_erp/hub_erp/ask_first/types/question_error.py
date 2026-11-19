# License: MIT


class QuestionError(Exception):
	"""A question in a company app's `hub_erp_ask_first` is not one Hub Core can ask and check.

	The message is for the company app's developer, so it names the action, the question and what to change.
	"""
