# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class Recipients:
	"""Who a Purchase Order is mailed to. An address is in `to` or in `cc`, never both, and none twice."""

	to: tuple[str, ...]
	cc: tuple[str, ...]
