# Runs inside the backend container, in the bench's sites/ folder, once, for `test-site.sh snapshot`:
# the framework's own first-run setup wizard (the one hub_erp's site setup calls) with neutral sample data, then
# Fiscal Years around today so a snapshot made once keeps working for years.
# License: MIT
from datetime import date

import frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

frappe.init(site="erp", sites_path=".")
frappe.connect()
frappe.set_user("Administrator")

year = date.today().year
result = setup_complete(
	{
		"language": "English",
		"country": "United States",
		"timezone": "America/New_York",
		"currency": "USD",
		"company_name": "Test Company",
		"company_abbr": "TC",
		"chart_of_accounts": "Standard",
		"fy_start_date": f"{year}-01-01",
		"fy_end_date": f"{year}-12-31",
	}
)
frappe.db.commit()
if (result or {}).get("status") != "ok" or not frappe.is_setup_complete():
	raise SystemExit(f"The setup wizard did not finish (it answered {result!r}).")

for y in range(year - 3, year + 6):
	if not frappe.db.exists("Fiscal Year", str(y)):
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": str(y),
				"year_start_date": f"{y}-01-01",
				"year_end_date": f"{y}-12-31",
			}
		).insert()
frappe.db.commit()
print("Setup wizard done. Company:", frappe.db.get_value("Company", {}, "name"))
frappe.destroy()
