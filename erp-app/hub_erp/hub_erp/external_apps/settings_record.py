# License: MIT
"""The External Apps Settings record (a Single DocType) and its External App rows."""

import frappe

from hub_erp.external_apps.types.external_app import ExternalApp

SETTINGS = "External Apps Settings"
ROWS = "apps"


def read_apps() -> list[ExternalApp]:
	"""The list the record holds now. The framework caches the record and clears it on every save."""
	settings = frappe.get_cached_doc(SETTINGS)
	return [app_from_row(row) for row in settings.get(ROWS) or []]


def write_apps(apps: list[ExternalApp]) -> None:
	"""Replaces the list in the record with `apps`."""
	settings = frappe.get_doc(SETTINGS)
	settings.set(ROWS, [])
	for app in apps:
		settings.append(
			ROWS,
			{
				"app_id": app.app_id,
				"title": app.title,
				"logo": app.logo,
				"url": app.url,
				"roles": "\n".join(app.roles),
			},
		)
	settings.save()


def app_from_row(row) -> ExternalApp:
	return ExternalApp(
		app_id=row.app_id or "",
		title=row.title or "",
		logo=row.logo or "",
		url=row.url or "",
		roles=tuple(role.strip() for role in (row.roles or "").splitlines() if role.strip()),
	)
