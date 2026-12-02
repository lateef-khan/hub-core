// License: MIT
// The Issue list (hooks.py `doctype_list_js`): a standard filter "Issue Type" for the types of a case. Issue's own `issue_type`
// is hidden (service/case_issue_types.py), and the framework does not make a standard filter of a Table MultiSelect, so this box
// filters on the Link of the Case Issue Type rows. A case with several types shows when any of them is the one picked.
// The framework loads this after the ERP's list script, so a filter that the ERP adds stays.
(() => {
	const settings = (frappe.listview_settings["Issue"] ||= {});
	const erpnext_configs = settings.custom_filter_configs;

	settings.custom_filter_configs = async () => {
		const erpnext = typeof erpnext_configs === "function" ? await erpnext_configs() : erpnext_configs || [];

		return [
			...erpnext,
			{
				fieldtype: "Link",
				label: __("Issue Type"),
				options: "Issue Type",
				// The field and DocType of the row, which is what the list's filter reads (base_list.js `get_standard_filters`).
				fieldname: "issue_type",
				doctype: "Case Issue Type",
				condition: "=",
			},
		];
	};
})();
