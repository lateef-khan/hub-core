# License: MIT

from collections.abc import Sequence

from hub_erp.external_apps.settings_record import read_apps, write_apps
from hub_erp.external_apps.types.external_app import ExternalApp
from hub_erp.external_apps.validate_apps import validate_apps


def apply_external_apps(apps: Sequence[ExternalApp]) -> bool:
	"""Makes the External Apps Settings record hold exactly `apps`. Returns True when it saved.

	The list is code, so an app added by hand in the record does not last. A record that already holds
	the list is not saved, so a second run changes nothing.
	"""
	wanted = list(apps)
	validate_apps(wanted)
	if read_apps() == wanted:
		return False
	write_apps(wanted)
	return True
