// License: MIT
frappe.ui.form.on("Exploded View", {
	setup(frm) {
		// The BOM is one of the machine's own, and not a cancelled one.
		frm.set_query("bom", () => ({ filters: { item: frm.doc.item, docstatus: ["!=", 2] } }));
	},
	item(frm) {
		frm.set_value("bom", null);
	},
});
