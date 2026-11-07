# License: MIT
"""What Tax Service Settings must hold before the service can be turned on."""

from frappe import _

from hub_erp.tax_service.types.provider_settings import ProviderSettings


def problems(
	enabled: bool,
	provider: str,
	provider_names: list[str],
	tax_account: str,
	credentials: ProviderSettings,
) -> list[str]:
	"""What is missing, one message each, when the service is on. A service that is off may be empty."""
	if not enabled:
		return []

	found = []
	if not provider:
		found.append(_("Choose the tax provider."))
	elif provider not in provider_names:
		found.append(_("{0} is not a tax provider an installed app lists.").format(provider))

	if not tax_account:
		found.append(_("Choose the Tax Account."))

	for label, value in (
		(_("Account ID"), credentials.account_id),
		(_("License Key"), credentials.license_key),
		(_("Company Code"), credentials.company_code),
	):
		if not value:
			found.append(_("Fill in the {0}.").format(label))

	return found
