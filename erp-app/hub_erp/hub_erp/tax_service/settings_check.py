# License: MIT
"""What Tax Service Settings must hold before the service can be turned on for a company."""

from frappe import _

from hub_erp.tax_service.types.company_row import CompanyRow


def problems(provider: str, provider_names: list[str], rows: list[CompanyRow]) -> list[str]:
	"""What is missing, one message each. The Provider is shared, so it is needed when any row is on. A row that is
	off may be empty."""
	found = []

	seen = set()
	for row in rows:
		if row.company in seen:
			found.append(_("{0} is on two rows. Keep one row for each company.").format(row.company))
		seen.add(row.company)

	active = [row for row in rows if row.enabled]
	if not active:
		return found

	if not provider:
		found.append(_("Choose the tax provider."))
	elif provider not in provider_names:
		found.append(_("{0} is not a tax provider an installed app lists.").format(provider))

	for row in active:
		found.extend(row_problems(row))

	return found


def row_problems(row: CompanyRow) -> list[str]:
	found = []

	if not row.tax_account:
		found.append(_("{0}: Choose the Tax Account.").format(row.company))
	elif row.tax_account_company != row.company:
		found.append(
			_("{0}: The Tax Account {1} belongs to {2}, not to {0}.").format(
				row.company, row.tax_account, row.tax_account_company
			)
		)

	for label, value in (
		(_("Account ID"), row.credentials.account_id),
		(_("License Key"), row.credentials.license_key),
		(_("Company Code"), row.credentials.company_code),
	):
		if not value:
			found.append(_("{0}: Fill in the {1}.").format(row.company, label))

	return found
