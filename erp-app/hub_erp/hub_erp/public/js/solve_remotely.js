// License: MIT
// "Solved remotely" on the Issue form (issue.js): a dialog that asks how it was solved (a Resolution Type, the company's own list) and what
// was done, then closes the case (`hub_erp.service.solve_remotely.solve`).
frappe.provide("hub_erp.service");

hub_erp.service.solve_remotely = function (frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();
	return saved.then(() => {
		const dialog = new frappe.ui.Dialog({
			title: __("Solved remotely · {0}", [frm.doc.name]),
			fields: [
				{
					fieldname: "resolution_type",
					fieldtype: "Link",
					options: "Resolution Type",
					label: __("Resolution Type"),
					get_query: () => ({ filters: { disabled: 0 } }),
				},
				{ fieldname: "resolution", fieldtype: "Small Text", label: __("Resolution"), reqd: 1 },
			],
			primary_action_label: __("Close case"),
			primary_action: ({ resolution_type, resolution }) =>
				hub_erp.data
					.act("hub_erp.service.solve_remotely.solve", { issue: frm.doc.name, resolution, resolution_type }, { clears: ["Issue"] })
					.then(() => {
						dialog.hide();
						frm.reload_doc();
					}),
		});
		dialog.show();
	});
};
