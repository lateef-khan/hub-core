// License: MIT
// "Transfer to new owner" and "Void warranty" on a Serial No (hooks.py `doctype_js`): what a support user does when a unit
// has a second owner. Each asks for a reason, and the server (service/transfer.py) does the rest.
frappe.provide("hub_erp.service");

hub_erp.service.ask_warranty_action = function (frm, { title, primary_label, fields, method }) {
	const dialog = new frappe.ui.Dialog({
		title,
		fields: [...fields, { fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }],
		primary_action_label: primary_label,
		primary_action(values) {
			hub_erp.data.act(method, { serial_no: frm.doc.name, ...values }, { clears: ["Serial No", "Warranty Coverage"] }).then(() => {
				dialog.hide();
				frm.reload_doc();
			});
		},
	});
	dialog.show();
};

hub_erp.service.add_warranty_buttons = function (frm) {
	if (frm.is_new()) return;
	if (frm.doc.customer) {
		frm.add_custom_button(
			__("Transfer to New Owner"),
			() =>
				hub_erp.service.ask_warranty_action(frm, {
					title: __("Transfer {0} to a new owner", [frm.doc.name]),
					primary_label: __("Transfer"),
					fields: [
						{
							fieldname: "to_customer",
							fieldtype: "Link",
							options: "Customer",
							label: __("New Owner"),
							reqd: 1,
							description: __("The warranty goes with the unit and keeps its dates."),
							get_query: () => ({ filters: { name: ["!=", frm.doc.customer] } }),
						},
					],
					method: "hub_erp.service.transfer.transfer_unit",
				}),
			__("Warranty")
		);
	}
	if (frm.doc.warranty_expiry_date) {
		frm.add_custom_button(
			__("Void Warranty"),
			() =>
				hub_erp.service.ask_warranty_action(frm, {
					title: __("Void the warranty of {0}", [frm.doc.name]),
					primary_label: __("Void"),
					fields: [],
					method: "hub_erp.service.transfer.void_warranty",
				}),
			__("Warranty")
		);
	}
};

frappe.ui.form.on("Serial No", {
	refresh(frm) {
		hub_erp.service.add_warranty_buttons(frm);
	},
});
