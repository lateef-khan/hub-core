// License: MIT
// Puts picked items into the item table of a form, and makes a new order from them.
import { invalidPicks } from "./picks.js";

// From this many picks, a progress bar shows: each one is a server call.
const PROGRESS_FROM = 5;
const FORM_WAIT_MS = 30000;

// Customer and Supplier are not asked for on a new Purchase Order or Material Request: the ERP's item trigger only
// refuses a row on a document with no Company, or a Sales Order with no Customer (validate_company_and_party).
const PARTY = { "Sales Order": { fieldname: "customer", label: "Customer" } };

// Adds the picks to `frm`'s table, one at a time. The item goes in through the ERP's own `item_code` trigger, so
// the price, UOM and warehouse fill in as when a person types the part (the way the framework's "Add Multiple" does).
// A part on one row of the table has its UOM and quantity set; a part on two rows or more is left alone, and named.
// The quantity is in the part's stock UOM (the tray's UOM), so the row's UOM is set to it before the quantity: the
// item trigger puts the Item's Sales UOM or Purchase UOM on the row. A trigger may not return its server call (the
// Material Request's does not), so the UOM and quantity wait until every open call is back. A table with no UOM (the
// Warranty Claim's Items) is added with `uom_field: null`.
export function add_to_table(frm, picks, options = {}) {
	const { table_field = "items", item_field = "item_code", qty_field = "qty", uom_field = "uom" } = options;
	const grid = frm.fields_dict[table_field].grid;
	const crowded = [];
	let added = 0;
	const show_progress = picks.length >= PROGRESS_FROM;

	const set_qty = (row, pick) =>
		(pick.stock_uom && uom_field
			? frappe.model.set_value(row.doctype, row.name, uom_field, pick.stock_uom)
			: Promise.resolve()
		).then(() => frappe.model.set_value(row.doctype, row.name, qty_field, pick.qty));
	const rows_of = (item_code) => (frm.doc[table_field] || []).filter((row) => row[item_field] === item_code);
	const tasks = picks.map((pick, index) => () => {
		show_progress && frappe.show_progress(__("Adding items"), index + 1, picks.length, pick.item_code, true);
		const rows = rows_of(pick.item_code);
		if (rows.length > 1) {
			crowded.push(pick.item_code);
			return;
		}
		if (rows.length === 1) {
			added++;
			return set_qty(rows[0], pick);
		}
		// A new document starts with one empty row; use it before making another.
		let row = (frm.doc[table_field] || []).find((candidate) => !candidate[item_field]);
		let ready = Promise.resolve();
		if (!row) {
			row = grid.add_new_row();
			ready = frappe.timeout(0.1);
		}
		added++;
		return ready
			.then(() => frappe.model.set_value(row.doctype, row.name, item_field, pick.item_code))
			.then(() => frappe.after_ajax())
			.then(() => set_qty(row, pick));
	});

	return frappe.run_serially(tasks).then(() => {
		show_progress && frappe.hide_progress();
		added && frappe.show_alert({ message: __("{0} items added", [added]), indicator: "green" });
		if (crowded.length) {
			frappe.msgprint(
				__("These items are on more than one row. Change them in the table: {0}", [crowded.join(", ")])
			);
		}
		return { added, crowded };
	});
}

// Opens a new `doctype` with the picks in its items. A Sales Order asks for the Customer first.
export function make_order(doctype, picks) {
	if (!picks.length) {
		frappe.msgprint(__("Tick at least one item first."));
		return Promise.resolve();
	}
	const bad = invalidPicks(picks);
	if (bad.length) {
		frappe.msgprint(__("Qty must be more than 0: {0}", [bad.map((pick) => pick.item_code).join(", ")]));
		return Promise.resolve();
	}
	const party = PARTY[doctype];
	if (!party) return open_order(doctype, picks, {});
	return new Promise((resolve) => {
		const dialog = new frappe.ui.Dialog({
			title: __("New {0}", [__(doctype)]),
			fields: [
				{
					fieldname: party.fieldname,
					label: __(party.label),
					fieldtype: "Link",
					options: party.label,
					reqd: 1,
				},
			],
			primary_action_label: __("Create"),
			primary_action(values) {
				dialog.hide();
				resolve(open_order(doctype, picks, values));
			},
		});
		dialog.show();
	});
}

function open_order(doctype, picks, values) {
	return new Promise((resolve, reject) => {
		const timer = setTimeout(() => {
			$(document).off("form-refresh", on_form);
			reject(new Error(`The new ${doctype} did not open`));
		}, FORM_WAIT_MS);
		const on_form = (_event, frm) => {
			if (frm.doctype !== doctype || !frm.is_new()) return;
			$(document).off("form-refresh", on_form);
			clearTimeout(timer);
			resolve(add_to_table(frm, picks));
		};
		$(document).on("form-refresh", on_form);
		frappe.new_doc(doctype, values);
	});
}
