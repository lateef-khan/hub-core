// License: MIT
// The Warranty Claim form (hooks.py `doctype_js`): what the coverage of its unit says on the Issue Date.
// The Case path bar (case_path.js) shows where the claim is in its case. A saved claim that is not
// Closed or Cancelled has the button "Book visit", the visit (hub_erp.service.visits.make_task; task.js then books the
// contractor); ERPNext's own "Maintenance Visit" button stays under Create. A part row whose Item is set starts Covered when the
// unit's coverage covers that Item (its own Warranty Component, else Support Settings' Component for unlisted parts; hub_erp.service.warranty_gate.line_covered).
// The server refuses a Covered line the coverage does not cover, unless an approver ticked Coverage Override.
// The coverage banner shows its status line, with the components under "See components".
// A saved claim that is not Cancelled shows what it costs the warranty and what the customer pays under the parts, and
// has the button "Make Sales Order" and, under Create, "Make Quotation", "Make Sales Invoice" and "Receive removed parts" when
// each has work to do (hub_erp.service.billing). A removed part in stock has "Scrap removed parts" and "Return removed parts to
// supplier", which asks for the supplier.
// The Items table has "Pick items": the Item Explorer in a dialog, on the model of the claim's serial, whose picks fill the table
// (`hub_erp.item_explorer.add_to_table`), each Covered as its coverage says on the claim's Issue Date.

function pick_items(frm) {
	if (["Closed", "Cancelled"].includes(frm.doc.status)) {
		frappe.msgprint(__("{0} is {1}.", [frm.doc.name, __(frm.doc.status)]));
		return Promise.resolve();
	}
	return frappe.require("item_explorer.bundle.js").then(() =>
		hub_erp.item_explorer.pick({
			title: __("Pick items · {0}", [frm.doc.name || __("New Warranty Claim")]),
			serial_no: frm.doc.serial_no,
			customer: frm.doc.customer,
			quote_args: { on_date: frm.doc.complaint_date },
			primary_label: __("Add to Items"),
			onDone: (picks, dialog) => {
				dialog.hide();
				hub_erp.item_explorer.add_to_table(frm, picks, { table_field: "parts", uom_field: null });
			},
		})
	);
}

function show_billing(frm) {
	const wrapper = frm.fields_dict.billing_summary?.$wrapper;
	if (wrapper) wrapper.empty();
	if (frm.is_new() || frm.doc.status === "Cancelled") return;
	const name = frm.doc.name;
	hub_erp.data.read("Warranty Claim", "hub_erp.service.billing.billing_summary", { source_name: name }).then((summary) => {
		if (frm.doc.name !== name) return;
		const money = (value) => format_currency(value, summary.currency);
		if (wrapper) {
			const labor = summary.labor_hours
				? __("{0} for {1} h", [money(summary.labor_amount), flt(summary.labor_hours, 2)])
				: money(0);
			wrapper.html(
				`<p class="text-muted"><b>${__("Warranty cost (covered parts)")}:</b> ${money(summary.warranty_cost)}
				&nbsp;·&nbsp; <b>${__("Customer pays")}:</b> ${money(summary.customer_pays)}
				(${__("parts")} ${money(summary.parts_amount)}, ${__("labor")} ${labor})</p>`
			);
		}
		const make = (label, method, group) =>
			frm.add_custom_button(
				label,
				() => frappe.model.open_mapped_doc({ method: `hub_erp.service.billing.${method}`, frm: frm }),
				group
			);
		if (summary.to_order) {
			make(__("Make Quotation"), "make_quotation", __("Create"));
			make(__("Make Sales Order"), "make_sales_order");
		}
		if (summary.can_invoice) make(__("Make Sales Invoice"), "make_sales_invoice", __("Create"));
		const call = (method, args) =>
			hub_erp.data
				.act(`hub_erp.service.billing.${method}`, { source_name: name, ...args }, { clears: ["Warranty Claim", "Stock Entry"] })
				.then((made) => frappe.set_route("Form", made[0].doctype, made[0].name));
		if (summary.to_receive) {
			frm.add_custom_button(__("Receive removed parts"), () => call("receive_removed_parts"), __("Create"));
		}
		if (summary.to_send_out) {
			frm.add_custom_button(__("Scrap removed parts"), () => call("scrap_removed_parts"), __("Create"));
			frm.add_custom_button(
				__("Return removed parts to supplier"),
				() =>
					frappe.prompt(
						[
							{
								fieldname: "supplier",
								fieldtype: "Link",
								options: "Supplier",
								label: __("Supplier"),
								reqd: 1,
							},
							{ fieldname: "supplier_rma_no", fieldtype: "Data", label: __("Supplier RMA No") },
						],
						(values) => call("return_removed_parts", values),
						__("Return removed parts to supplier"),
						__("Make Purchase Return")
					),
				__("Create")
			);
		}
	});
}

// Desk runs a table's field events from the handlers of the child DocType, not of the form's. The answer is dropped when
// the row's Item changed again while it was on its way.
frappe.ui.form.on("Warranty Claim Part", {
	item_code(frm, cdt, cdn) {
		const item_code = locals[cdt][cdn].item_code;
		if (!item_code) return;
		return hub_erp.data
			.read("Warranty Coverage", "hub_erp.service.warranty_gate.line_covered", {
				serial_no: frm.doc.serial_no,
				item_code,
				on_date: frm.doc.complaint_date,
			})
			.then((covered) => {
				const row = locals[cdt][cdn];
				if (row && row.item_code === item_code) return frappe.model.set_value(cdt, cdn, "covered", covered);
			});
	},
});

frappe.ui.form.on("Warranty Claim", {
	setup(frm) {
		// A part's visit is a Task of this claim (hub_erp.service.visits.check_part_visits).
		frm.set_query("task", "parts", () => ({ filters: { warranty_claim: frm.doc.name } }));
	},

	refresh(frm) {
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date, { collapsed: true });
		show_billing(frm);
		hub_erp.service.show_case_path(frm);
		frm.fields_dict.parts.grid.add_custom_button(__("Pick items"), () => pick_items(frm));
		if (!frm.is_new() && !["Closed", "Cancelled"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Book visit"), () =>
				frappe.model.open_mapped_doc({
					method: "hub_erp.service.visits.make_task",
					frm: frm,
				})
			);
		}
	},

	serial_no(frm) {
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date, { collapsed: true });
	},
});
