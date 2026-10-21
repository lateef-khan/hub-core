// License: MIT
// The Maintenance Schedule form (hooks.py `doctype_js`): Create > "Task" opens a planned visit for one of the pending
// rows (hub_erp.service.visits.make_task_from_schedule). ERPNext's own "Maintenance Visit" button stays.
frappe.ui.form.on("Maintenance Schedule", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		const pending = (frm.doc.schedules || []).filter((row) => row.completion_status === "Pending");
		if (!pending.length) return;
		frm.add_custom_button(__("Task"), () => hub_erp.service.pick_schedule_row(frm, pending), __("Create"));
	},
});

frappe.provide("hub_erp.service");

// Asks which pending row the visit is for, then opens the Task made for it.
hub_erp.service.pick_schedule_row = function (frm, pending) {
	const label = (row) => `#${row.idx} ${frappe.datetime.str_to_user(row.scheduled_date)} ${row.item_name || row.item_code}`;
	const dialog = new frappe.ui.Dialog({
		title: __("Plan a visit"),
		fields: [
			{
				fieldname: "row",
				fieldtype: "Select",
				label: __("Pending visit"),
				options: pending.map(label),
				default: label(pending[0]),
				reqd: 1,
			},
		],
		primary_action_label: __("Make Task"),
		primary_action(values) {
			const row = pending.find((candidate) => label(candidate) === values.row);
			dialog.hide();
			frappe.call({
				method: "hub_erp.service.visits.make_task_from_schedule",
				args: { source_name: frm.doc.name, row: row.name },
				callback(r) {
					if (!r.message) return;
					frappe.model.sync(r.message);
					frappe.set_route("Form", r.message.doctype, r.message.name);
				},
			});
		},
	});
	dialog.show();
};
