// License: MIT
// The visit (a Task of a Warranty Claim or a Maintenance Schedule row, hooks.py `doctype_js`): a visit of a Warranty Claim shows the
// Case path bar (case_path.js). "Book visit" opens the Contractor Explorer in a dialog with the visit's area and model as filters
// (public/js/contractor_explorer.bundle.js). The pick writes the contractor on the visit and sends it the job
// (`contractors.api.book_visit`); "No contractor can take it" writes why instead. The Contractor field offers only Suppliers of
// the contractor group.
frappe.provide("hub_erp.service");

const CONTRACTORS_API = "hub_erp.service.contractors.api";

hub_erp.service.is_visit = (doc) => !!(doc.warranty_claim || doc.make_claim || doc.maintenance_schedule_detail);

frappe.ui.form.on("Task", {
	setup(frm) {
		frm.set_query("contractor", () => ({
			filters: frm.contractor_group ? [["Supplier", "supplier_group", "descendants of (inclusive)", frm.contractor_group]] : [],
		}));
	},

	onload(frm) {
		frappe.xcall(`${CONTRACTORS_API}.contractor_group`).then((group) => (frm.contractor_group = group));
	},

	refresh(frm) {
		if (frm.doc.warranty_claim) hub_erp.service.show_case_path(frm);
		if (!hub_erp.service.is_visit(frm.doc) || ["Completed", "Cancelled"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Book visit"), () => hub_erp.service.book_visit(frm));
	},
});

// A new or changed visit is saved first: the booking is written on the saved visit.
hub_erp.service.book_visit = function (frm) {
	const saved = frm.is_dirty() || frm.is_new() ? frm.save() : Promise.resolve();
	saved
		.then(() =>
			Promise.all([
				frappe.xcall(`${CONTRACTORS_API}.picker_filters`, { task: frm.doc.name }),
				frappe.require("contractor_explorer.bundle.js"),
			])
		)
		.then(([filters]) =>
			hub_erp.contractor_explorer.pick({
				title: __("Book visit · {0}", [frm.doc.subject || frm.doc.name]),
				filters,
				onPick: (row, dialog) => book(frm, dialog, { contractor: row.supplier }),
				onNone: (dialog) =>
					frappe.prompt(
						{ fieldname: "reason", fieldtype: "Small Text", label: __("No Contractor Reason"), reqd: 1 },
						({ reason }) => book(frm, dialog, { no_contractor_reason: reason }),
						__("No contractor can take it"),
						__("Save")
					),
			})
		);
};

function book(frm, dialog, args) {
	return frappe.xcall(`${CONTRACTORS_API}.book_visit`, { task: frm.doc.name, ...args }).then((booked) => {
		dialog.hide();
		frm.reload_doc();
		let message = __("No contractor takes this visit.");
		if (booked.contractor) {
			message = booked.emailed
				? __("{0} takes this visit. The job was emailed to them.", [booked.contractor])
				: __("{0} takes this visit.", [booked.contractor]);
		}
		frappe.show_alert({ message, indicator: "green" });
		if (booked.email_problem) frappe.show_alert({ message: booked.email_problem, indicator: "orange" }, 10);
	});
}
