# License: MIT
"""A finished good filter value for a field that links to a tree, such as Item Group."""

from dataclasses import dataclass


@dataclass(frozen=True, init=False)
class InTree:
	"""In a `filters` dict of the finished good filter: the field is one of these groups, or any group under one of them
	(`{"item_group": InTree("Finished Goods")}`). A plain value or list matches only the groups it names."""

	values: tuple[str, ...]

	def __init__(self, *values: str):
		object.__setattr__(self, "values", tuple(values))
