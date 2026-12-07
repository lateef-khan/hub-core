# License: MIT
"""What Tracking Settings must hold when it is saved: each row names a provider an installed app lists, once, and has
its key, and its Secret Key when the provider needs one. A provider with no key could never answer."""

from collections.abc import Collection

from frappe import _

from hub_erp.shipping.tracking.types.service_row import ServiceRow


def problems(
	rows: list[ServiceRow], listed: Collection[str], needs_secret: Collection[str] = ()
) -> list[str]:
	"""What is wrong, one message each. `listed` is the names of the providers the installed apps list, `needs_secret`
	those of them that log in with a Secret Key too."""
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

		if row.service not in listed:
			found.append(
				_("Row {0}: {1} is not a tracking provider an installed app lists.").format(
					row.index, row.service
				)
			)
		elif not row.has_key:
			found.append(
				_("Row {0}: {1} needs an API key. Add its key, or remove the row.").format(
					row.index, row.service
				)
			)

		if row.service in needs_secret and not row.has_secret:
			found.append(
				_("Row {0}: {1} needs a Secret Key. Add its Secret Key, or remove the row.").format(
					row.index, row.service
				)
			)

	return found
