// License: MIT
// The RMA form. Once it is submitted (authorized), a button for each thing a line's outcome needs. Each makes a draft
// of an ERPNext document, or records that the unit arrived or went back (hub_erp.service.rma.actions); the lines
// picked in the grid are the ones it acts on, and with none picked it acts on every line it fits. A line that
// cannot do what the button says is told so by the server.
const ACTIONS = "hub_erp.service.rma.actions.";
// What a button may change: the RMA, and the drafts and records it makes.
const RMA_CHANGES = ["RMA", "Sales Invoice", "Sales Order", "Warranty Claim", "Serial No", "Stock Entry", "Purchase Receipt"];

// The buttons, in the order a unit meets them. `fits` says which lines a button is for.
const BUTTONS = [
	{ method: "receive", label: __("Receive"), fits: (row) => takes_unit_in(row) && !row.received_on && !row.receipt_name },
	{ method: "make_credit_note", label: __("Make Credit Note"), fits: (row) => row.outcome === "Refund" && !row.receive_unit && !row.credit_note && !row.receipt_name },
	{ method: "make_replacement_order", label: __("Make Replacement Order"), fits: (row) => row.outcome === "Replace" && !row.sales_order },
	{ method: "make_warranty_claim", label: __("Make Warranty Claim"), fits: (row) => row.outcome === "Repair" && !row.warranty_claim },
	{ method: "mark_received", label: __("Mark Received"), fits: (row) => keeps_unit(row) && !row.received_on },
	{ method: "mark_returned", label: __("Mark Returned"), fits: (row) => keeps_unit(row) && row.received_on && !row.returned_on },
	{ method: "return_to_supplier", label: __("Return to Supplier"), fits: (row) => takes_unit_in(row) && row.received_on && row.serial_no && !row.supplier_return },
];

function takes_unit_in(row) {
	return (row.outcome === "Refund" || row.outcome === "Replace") && row.receive_unit;
}

function keeps_unit(row) {
	return row.outcome === "Repair" || row.outcome === "Return";
}

function picked_rows(frm) {
	return frm.fields_dict.items.grid.get_selected_children().map((row) => row.name);
}

function show_made(made) {
	if (made?.length === 1) {
		frappe.set_route("Form", made[0].doctype, made[0].name);
	}
}

function run(frm, method, args) {
	return hub_erp.data.act(ACTIONS + method, { name: frm.doc.name, rows: picked_rows(frm), ...args }, { clears: RMA_CHANGES }).then((made) => {
		if (made?.length) {
			show_made(made);
		} else {
			frm.reload_doc();
		}
	});
}

// The button asks first for what only a person knows: a date, or the supplier's number.
function ask(frm, method, fields, title) {
	frappe.prompt(fields, (values) => run(frm, method, values), title, __("Continue"));
}

const ASK = {
	mark_received: (frm) => ask(frm, "mark_received", [{ fieldname: "received_on", fieldtype: "Date", label: __("Received On"), default: frappe.datetime.get_today(), reqd: 1 }], __("The unit arrived")),
	mark_returned: (frm) => ask(frm, "mark_returned", [{ fieldname: "returned_on", fieldtype: "Date", label: __("Returned On"), default: frappe.datetime.get_today(), reqd: 1 }], __("The unit went back")),
	return_to_supplier: (frm) =>
		ask(
			frm,
			"return_to_supplier",
			[
				{ fieldname: "supplier_rma_no", fieldtype: "Data", label: __("Supplier RMA No") },
				{ fieldname: "purchase_receipt", fieldtype: "Link", options: "Purchase Receipt", label: __("Purchase Receipt"), description: __("The receipt the unit came in on. Empty: the one on its Serial No.") },
			],
			__("Return to the supplier")
		),
	// One claim mends one unit: the first line picked, or the first that needs a claim.
	make_warranty_claim: (frm) => {
		const fits = BUTTONS.find((button) => button.method === "make_warranty_claim").fits;
		const row = picked_rows(frm)[0] || frm.doc.items.find(fits).name;
		hub_erp.data.act(ACTIONS + "make_warranty_claim", { name: frm.doc.name, row }, { clears: RMA_CHANGES }).then(show_made);
	},
};

frappe.ui.form.on("RMA", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1) return;
		for (const { method, label, fits } of BUTTONS) {
			if (!frm.doc.items.some(fits)) continue;
			frm.add_custom_button(label, () => (ASK[method] ? ASK[method](frm) : run(frm, method)), __("Actions"));
		}
	},
});
