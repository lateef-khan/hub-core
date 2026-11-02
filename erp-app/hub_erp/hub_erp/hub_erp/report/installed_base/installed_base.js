// License: MIT
// The units a customer has: where each is installed, and until when each warranty component covers it.
frappe.query_reports["Installed Base"] = {
	filters: [
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", reqd: 1 },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
	],
};
