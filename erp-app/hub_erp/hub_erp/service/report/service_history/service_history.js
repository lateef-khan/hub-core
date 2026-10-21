// License: MIT
// Everything that happened to one unit: stock movements, installation, coverage, claims, visits and issues.
frappe.query_reports["Service History"] = {
	filters: [{ fieldname: "serial_no", label: __("Serial No"), fieldtype: "Link", options: "Serial No", reqd: 1 }],
};
