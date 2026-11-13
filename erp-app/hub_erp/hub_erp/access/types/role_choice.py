# License: MIT
"""One row of the role choices table (`access/choices.py`)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RoleChoice:
	"""The roles one Hub Core screen or action uses. `key` is one of the keys in `access/choices.py`."""

	key: str
	roles: tuple[str, ...]
