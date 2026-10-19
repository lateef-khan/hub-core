// License: MIT
// Enabled Items of the same Item Group with the same attribute values as the chosen Item.
frappe.query_reports["Same Spec Items"] = {
	filters: [
		{
			fieldname: "item",
			label: __("Item"),
			fieldtype: "Link",
			options: "Item",
			reqd: 1,
		},
	],
};
