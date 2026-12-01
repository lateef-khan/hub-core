// License: MIT
// How many cases each issue type has, by status. A case with two types counts under both (service/case_issue_types.py).
frappe.query_reports["Issue Summary by Issue Type"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
		},
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "priority", label: __("Priority"), fieldtype: "Link", options: "Issue Priority" },
	],
};
