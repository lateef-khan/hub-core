// License: MIT
// The Warranty Claim form (hooks.py `doctype_js`): what the coverage of its unit says on the Issue Date. A new claim,
// or one whose Serial No changes, also gets the two Covered checks from that answer, as the server does when it saves
// (`hub_erp.service.claims.fill_coverage`). The checks stay read-only until that save, so the save does not undo a
// person's change; a person can change them after that. When the Serial No goes back to the saved one, the checks go
// back to their saved values. The Case path bar (case_path.js) shows where the claim is in its case. A saved claim that is not
// Closed or Cancelled has the button "Book visit", the visit (hub_erp.service.visits.make_task; task.js then books the
// contractor); ERPNext's own "Maintenance Visit" button stays under Create. A new part row starts Covered when the claim's Parts
// Covered is set; once its item is picked, it shows the Warranty Component its Item Group falls under (none: the default Parts),
// and is Covered as the unit's coverage says of that component on the Issue Date, or as the claim's Parts Covered says when it
// has no unit (`hub_erp.service.claims.part_coverage`). The coverage banner shows its status line, with the parts under
// "See parts".
// A saved claim that is not Cancelled shows what it costs the warranty and what the customer pays under the parts, and
// has the button "Make Sales Order" and, under Create, "Make Quotation", "Make Sales Invoice" and "Receive removed parts" when
// each has work to do (hub_erp.service.billing). A removed part in stock has "Scrap removed parts" and "Return removed parts to
// supplier", which asks for the supplier.
// The Items table has "Pick items": the Item Explorer in a dialog, on the model of the claim's serial, whose picks fill the table
// (`hub_erp.item_explorer.add_to_table`), each with the claim's Parts Covered.
const COVERAGE_CHECKS = ["parts_covered", "labor_covered"];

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
			quote_args: { parts_covered: frm.doc.parts_covered ? 1 : 0 },
			primary_label: __("Add to Items"),
			onDone: (picks, dialog) => {
				dialog.hide();
				hub_erp.item_explorer.add_to_table(frm, picks, { table_field: "parts", uom_field: null });
			},
		})
	);
}

function lock_coverage_checks(frm) {
	const locked = frm.is_new() || frm.doc.serial_no !== frm.saved_serial_no;
	COVERAGE_CHECKS.forEach((field) => frm.set_df_property(field, "read_only", locked ? 1 : 0));
	return locked;
}

function show_billing(frm) {
	const wrapper = frm.fields_dict.billing_summary && frm.fields_dict.billing_summary.$wrapper;
	if (wrapper) wrapper.empty();
	if (frm.is_new() || frm.doc.status === "Cancelled") return;
	const name = frm.doc.name;
	frappe.xcall("hub_erp.service.billing.billing_summary", { source_name: name }).then((summary) => {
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
			frappe
				.xcall(`hub_erp.service.billing.${method}`, { source_name: name, ...args })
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

// Desk runs a table's add event from the handlers of the child DocType, not of the form's.
frappe.ui.form.on("Warranty Claim Part", {
	parts_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "covered", frm.doc.parts_covered ? 1 : 0);
	},

	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const item_code = row.item_code;
		if (!item_code) return;
		return frappe
			.xcall("hub_erp.service.claims.part_coverage", {
				serial_no: frm.doc.serial_no || null,
				item_code,
				on_date: frm.doc.complaint_date,
				parts_covered: frm.doc.parts_covered ? 1 : 0,
			})
			.then((answer) => {
				// A slow answer for an item that has since been changed is dropped.
				if (locals[cdt][cdn]?.item_code !== item_code) return;
				return frappe.model.set_value(cdt, cdn, { warranty_component: answer.warranty_component, covered: answer.covered });
			});
	},
});

frappe.ui.form.on("Warranty Claim", {
	setup(frm) {
		// A part's visit is a Task of this claim (hub_erp.service.visits.check_part_visits).
		frm.set_query("task", "parts", () => ({ filters: { warranty_claim: frm.doc.name } }));
	},

	refresh(frm) {
		if (!frm.is_dirty()) {
			frm.saved_serial_no = frm.doc.serial_no;
			frm.saved_checks = COVERAGE_CHECKS.map((field) => frm.doc[field]);
		}
		lock_coverage_checks(frm);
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
		const locked = lock_coverage_checks(frm);
		const serial_no = frm.doc.serial_no;
		if (!locked) COVERAGE_CHECKS.forEach((field, i) => frm.set_value(field, frm.saved_checks[i]));
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date, { collapsed: true }).then((answer) => {
			if (!answer || !locked || frm.doc.serial_no !== serial_no) return;
			frm.set_value("parts_covered", answer.parts_covered);
			frm.set_value("labor_covered", answer.labor_covered);
		});
	},
});
