# License: MIT
"""What Tracking Settings must hold when it is saved: each row names a provider an installed app lists, once, and an
enabled row has the key its provider needs. A provider that needs a key and has none could never answer."""

from collections.abc import Mapping

from frappe import _

from hub_erp.shipping.tracking.types.service_row import ServiceRow


def problems(rows: list[ServiceRow], needs_key: Mapping[str, bool]) -> list[str]:
	"""What is wrong, one message each. `needs_key` has each listed provider's name and whether it needs a key. A row
	that is off may have no key."""
	found = []

	seen = set()
	for row in rows:
		if row.service in seen:
			found.append(
				_("Row {0}: {1} is on two rows. Keep one row for each provider.").format(
					row.index, row.service
				)
			)
		seen.add(row.service)

		if row.service not in needs_key:
			found.append(
				_("Row {0}: {1} is not a tracking provider an installed app lists.").format(
					row.index, row.service
				)
			)
		elif row.enabled and needs_key[row.service] and not row.has_key:
			found.append(
				_("Row {0}: {1} needs an API key. Add its key, or turn the row off.").format(
					row.index, row.service
				)
			)

	return found
