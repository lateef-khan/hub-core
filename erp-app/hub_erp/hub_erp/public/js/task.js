// License: MIT
// The visit (a Task of a Warranty Claim or a Maintenance Schedule row, hooks.py `doctype_js`): a visit of a Warranty Claim shows the
// Case path bar (case_path.js). "Book visit" opens the Contractor Explorer in a dialog with the visit's area and model as filters
// (public/js/contractor_explorer.bundle.js). The pick offers the visit to that contractor, who accepts or declines it in Field
// Service (`contractors.api.book_visit`); "No contractor can take it" writes why instead. The Contractor field offers only Suppliers of
// the contractor group. A job the contractor finished waits for review: Approve result (with the hours corrected, if need be) completes
// it, Send back (with a note) returns it to the contractor, and Undo approval takes an approval back
// (`contractors.review`, the rights are the Task's write right). An approved contractor job has Make Purchase Invoice for a person who
// may create a Purchase Invoice: a draft from the job's Purchase Order for the office to check, or the one the job already has
// (`contractors.purchase_invoice`).
frappe.provide("hub_erp.service");

const CONTRACTORS_API = "hub_erp.service.contractors.api";
const REVIEW_API = "hub_erp.service.contractors.review";
const INVOICE_API = "hub_erp.service.contractors.purchase_invoice";

hub_erp.service.is_visit = (doc) => !!(doc.warranty_claim || doc.make_claim || doc.maintenance_schedule_detail);

frappe.ui.form.on("Task", {
	setup(frm) {
		frm.set_query("contractor", () => ({
			filters: frm.contractor_group ? [["Supplier", "supplier_group", "descendants of (inclusive)", frm.contractor_group]] : [],
		}));
	},

	onload(frm) {
		hub_erp.data.read("Supplier Group", `${CONTRACTORS_API}.contractor_group`).then((group) => (frm.contractor_group = group));
	},

	refresh(frm) {
		if (frm.doc.warranty_claim) hub_erp.service.show_case_path(frm);
		if (!hub_erp.service.is_visit(frm.doc)) return;
		if (hub_erp.service.waits_for_review(frm.doc)) {
			frm.add_custom_button(__("Approve result"), () => hub_erp.service.approve_result(frm));
			frm.add_custom_button(__("Send back"), () => hub_erp.service.send_back_result(frm));
			return;
		}
		if (frm.doc.status === "Completed" && frm.doc.contractor) {
			if (frappe.model.can_create("Purchase Invoice")) {
				frm.add_custom_button(__("Make Purchase Invoice"), () => hub_erp.service.make_purchase_invoice(frm));
			}
			frm.add_custom_button(__("Undo approval"), () => hub_erp.service.undo_approval(frm));
			return;
		}
		if (["Completed", "Cancelled"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Book visit"), () => hub_erp.service.book_visit(frm));
	},
});

// A contractor's finished job: Pending Review, or Overdue with a Review Date (the ERP's daily job turns a late review Overdue).
hub_erp.service.waits_for_review = (doc) =>
	!!doc.contractor && (doc.status === "Pending Review" || (doc.status === "Overdue" && !!doc.review_date));

// The three review calls save a changed form first, then run on the saved job and reload it.
function review(frm, method, args, message) {
	const saved = frm.is_dirty() || frm.is_new() ? frm.save() : Promise.resolve();
	return saved
		.then(() => hub_erp.data.act(`${REVIEW_API}.${method}`, { task: frm.doc.name, ...args }, { clears: ["Task", "Purchase Order"] }))
		.then(() => {
			frm.reload_doc();
			if (message) frappe.show_alert({ message, indicator: "green" });
		});
}

// The hours start as the contractor wrote them. For an hourly contractor they become the hours of its Purchase Order.
hub_erp.service.approve_result = (frm) =>
	frappe.prompt(
		{
			fieldname: "hours",
			fieldtype: "Float",
			label: __("Hours on site"),
			default: frm.doc.contractor_hours || undefined,
			description: __("An hourly contractor is paid for these hours: they replace the hours on its Purchase Order."),
		},
		({ hours }) => review(frm, "approve_result", { hours }, __("The result is approved.")),
		__("Approve result"),
		__("Approve")
	);

hub_erp.service.send_back_result = (frm) =>
	frappe.prompt(
		{ fieldname: "note", fieldtype: "Small Text", label: __("Note for the contractor"), reqd: 1 },
		({ note }) => review(frm, "send_back_result", { note }, __("The result is sent back.")),
		__("Send back"),
		__("Send back")
	);

hub_erp.service.undo_approval = (frm) =>
	frappe.confirm(__("Undo the approval? The job waits for review again."), () => review(frm, "undo_approval", {}, __("The approval is undone.")));

// The server makes the draft, or gives the job's invoice if it has one; either is opened.
hub_erp.service.make_purchase_invoice = (frm) => {
	const saved = frm.is_dirty() || frm.is_new() ? frm.save() : Promise.resolve();
	return saved
		.then(() => hub_erp.data.act(`${INVOICE_API}.make_purchase_invoice`, { task: frm.doc.name }, { clears: ["Task", "Purchase Invoice"] }))
		.then(({ purchase_invoice, made }) => {
			if (made) frappe.show_alert({ message: __("A draft Purchase Invoice is made. Check it, then submit it."), indicator: "green" });
			frappe.set_route("Form", "Purchase Invoice", purchase_invoice);
		});
};

// A new or changed visit is saved first: the booking is written on the saved visit.
hub_erp.service.book_visit = function (frm) {
	const saved = frm.is_dirty() || frm.is_new() ? frm.save() : Promise.resolve();
	saved
		.then(() =>
			Promise.all([
				hub_erp.data.read("Task", `${CONTRACTORS_API}.picker_filters`, { task: frm.doc.name }),
				frappe.require("contractor_explorer.bundle.js"),
			])
		)
		.then(([filters]) =>
			hub_erp.contractor_explorer.pick({
				title: __("Book visit · {0}", [frm.doc.subject || frm.doc.name]),
				filters,
				// The Hours of the picker are the hours the offer estimates.
				onPick: (row, dialog) => book(frm, dialog, { contractor: row.supplier, estimate_hours: dialog.get_value("hours") }),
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
	return hub_erp.data.act(`${CONTRACTORS_API}.book_visit`, { task: frm.doc.name, ...args }, { clears: ["Task", "Assignment Offer"] }).then((booked) => {
		dialog.hide();
		frm.reload_doc();
		const message = booked.contractor
			? __("The visit is offered to {0}. They answer by {1}.", [booked.contractor, booked.reply_by])
			: __("No contractor takes this visit.");
		frappe.show_alert({ message, indicator: "green" });
	});
}
