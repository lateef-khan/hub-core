// License: MIT
// The Tree view of Issue Type (hooks.py `doctype_tree_js`, service/issue_type_tree.py). An Issue Type is named by hand
// (its name is not a field), so the "Add" dialog asks for the name as `__newname`, which the framework uses for such a DocType.
// The parent is the group that was selected, so the dialog does not ask for it.
frappe.treeview_settings["Issue Type"] = {
	fields: [
		{ fieldtype: "Data", fieldname: "__newname", label: __("New Issue Type Name"), reqd: true },
		{
			fieldtype: "Check",
			fieldname: "is_group",
			label: __("Is Group"),
			description: __("Further types can only be added under a type marked as a group"),
		},
	],
	ignore_fields: ["parent_issue_type"],
};
