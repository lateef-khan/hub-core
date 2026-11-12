# License: MIT


class TryLater(Exception):
	"""Raised by the work of a merged job's key that cannot be done now, for a reason that is not the key's own (the
	services it needs are known to be down). The key waits `seconds` and spends no try (shared/merged_jobs.py)."""

	def __init__(self, seconds: float):
		super().__init__(f"Try again in {seconds:g} seconds")
		self.seconds = seconds
