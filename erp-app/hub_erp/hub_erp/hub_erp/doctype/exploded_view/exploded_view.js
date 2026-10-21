// License: MIT
frappe.ui.form.on("Exploded View", {
	setup(frm) {
		// The BOM is one of the machine's own, and not a cancelled one.
		frm.set_query("bom", () => ({ filters: { item: frm.doc.item, docstatus: ["!=", 2] } }));
		// The import runs in the background and says when it is done.
		frappe.realtime.on("exploded_view_import", (data) => {
			if (data.name === frm.doc.name) frm.reload_doc();
		});
	},
	refresh(frm) {
		if (frm.is_new() || !frm.doc.drawing) return;
		frm.add_custom_button(__("Open in the viewer"), () => frappe.set_route("exploded-view-viewer", frm.doc.name));
	},
	item(frm) {
		frm.set_value("bom", null);
	},
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.drawing && !frm.is_dirty()) {
			frm.add_custom_button(__("Import from PDF"), () => import_from_pdf(frm));
		}
		if (["Queued", "Running"].includes(frm.doc.import_status)) {
			frm.dashboard.set_headline(__("The import is {0}. The page shows the result when it is done.", [__(frm.doc.import_status)]));
		}
		if ((frm.doc.hotspots || []).length) {
			frm.add_custom_button(__("Mark all as checked"), () => mark_checked(frm), __("Hotspots"));
			mark_unmatched(frm);
		}
	},
});

function import_from_pdf(frm) {
	const checked = (frm.doc.hotspots || []).filter((row) => row.checked).length;
	const keep = checked
		? __("The {0} checked callouts stay. The other callouts are replaced.", [checked])
		: __("Callouts already on the drawing are replaced.");
	frappe.confirm(`${__("Read the PDF and make the drawing and its callouts?")} ${keep}`, () => {
		frappe.call({
			method: "hub_erp.exploded_view.job.import_from_pdf",
			args: { name: frm.doc.name },
			freeze: true,
			callback: () => frm.reload_doc(),
		});
	});
}

function mark_checked(frm) {
	(frm.doc.hotspots || []).forEach((row) => frappe.model.set_value(row.doctype, row.name, "checked", 1));
	frm.dirty();
}

// A callout that names no BOM line is the thing to look at first: show its row in red, and say how many.
function mark_unmatched(frm) {
	frappe.call({
		method: "hub_erp.exploded_view.api.get_view",
		args: { name: frm.doc.name },
		callback: ({ message }) => {
			if (!message || !message.callout_field) return;
			const lonely = new Set(message.hotspots.filter((spot) => !spot.lines.length).map((spot) => spot.name));
			const grid = frm.fields_dict.hotspots.grid;
			(grid.grid_rows || []).forEach((row) => {
				row.wrapper.find(".data-row .col").css("background-color", lonely.has(row.doc.name) ? "var(--bg-red)" : "");
			});
			if (lonely.size) {
				frm.dashboard.add_comment(
					__("{0} of {1} callouts name no BOM line (red).", [lonely.size, message.hotspots.length]),
					"orange",
					true,
				);
			}
		},
	});
}
