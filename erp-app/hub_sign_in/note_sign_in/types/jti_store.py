# License: MIT

from typing import Protocol


class JtiStore(Protocol):
	def claim(self, jti: str, ttl_seconds: int) -> bool:
		"""Remembers `jti` for `ttl_seconds`. False if it was already remembered."""
		...
