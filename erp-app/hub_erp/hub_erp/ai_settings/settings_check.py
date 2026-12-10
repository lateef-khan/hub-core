# License: MIT
"""What AI Settings must hold when it is saved: each model server has a web address and a model, or Agno could never
call it."""

from urllib.parse import urlsplit

from frappe import _

from hub_erp.ai_settings.types.server_row import ServerRow

SCHEMES = {"http", "https"}


def problems(rows: list[ServerRow]) -> list[str]:
	"""What is wrong, one message each."""
	found = []

	for row in rows:
		address = urlsplit(row.address)

		if address.scheme not in SCHEMES or not address.netloc:
			found.append(
				_(
					"Row {0}: the address must start with https:// or http://, such as https://api.openai.com/v1."
				).format(row.index)
			)

		if not row.model.strip():
			found.append(_("Row {0}: name the model to ask at this server.").format(row.index))

	return found
