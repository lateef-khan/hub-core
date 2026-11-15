// License: MIT
// The end of the pack flow on a Delivery Note or a Pick List (hooks.py `doctype_js` loads this file after `part_scan.js`):
// the tracking and the finish.
//
// - The **Scan Tracking** box takes the tracking barcode of the carrier's label and puts it on ERPNext's own Transport
//   Receipt No. The server writes it at once and refuses an obvious mis-scan (this note's number, a part); see
//   shipping/scan.py `scan_tracking`. Another open pick sheet's number opens that sheet, as in Scan Part. The note's
//   Transporter shows under the box.
// - The "No tracking" code (scanned into either box) and the **Finish without tracking** button say the order goes with no
//   carrier (customer pickup, own van). The note then needs no Transport Receipt No.
// - **Auto finish**: when every part is scanned and tracking is in or "No tracking" was given, in any order, the note is
//   submitted with no "Permanently Submit?" question. The server stays the gate: `check_scanned` (before_submit) refuses a
//   note with a part not scanned. Then the packer sees "Done. Scan the next sheet.", and the next sheet's number is
//   scanned as before (`scan_to_open.js`). A Pick List finishes the same way, through the plug's own `finish`: the server
//   submits the list, makes its Delivery Note and submits that, with the tracking on it (shipping/finish.py).
// - A pick sheet that **waits for hand-over** (a Pickup point's: the plug's `waits_for_hand_over(doc)`) is never submitted
//   by the finish, and has no tracking: the buyer collects it, and the Hand over action submits it (shipping/actions.py).
//   When every part is scanned the packer is told it is packed.
// - The cursor goes where the next scan goes: Scan Tracking after the last part, Scan Part while a part is still to scan.
//   A sheet opened again moves the cursor to Scan Tracking when the server says no part is left to scan
//   (shipping/scan.py `still_short`) and the note has no tracking number yet.
//
// `hub_erp.pack_finish.attach(plug)` puts this on one DocType. The plug gives `doctype`, `in_flow(doc)`, `part_field` (the
// Scan Part box), `tracking_field` (the Scan Tracking box), `number_field` (the field that holds the tracking number) and
// `carrier_field` (the Transporter). It may give `carrier_name_field` (the Transporter's name), `no_carrier_message` (what
// the box says with no Transporter), `server_args` (more arguments for the server's calls, which tell a Pick List from a
// note), `waits_for_hand_over(doc)` (true for a sheet the finish leaves for Hand over) and `finish(frm, { no_tracking })` (a promise: the plug's own finish, instead of submitting the form). It answers
// `refresh(frm)`, `after_save(frm, answer)` and `skip_tracking(frm)`, which the plug hands to `hub_erp.part_scan.attach`.
(() => {
	frappe.provide("hub_erp.pack_finish");

	// The finish rule: `short` are the lines with parts still to scan. The `tracking` is a number on the note.
	hub_erp.pack_finish.is_finished = ({ short, tracking, no_tracking }) =>
		short.length === 0 && Boolean(tracking || no_tracking);

	const SCAN_TRACKING = "hub_erp.shipping.scan.scan_tracking";
	const SKIP_TRACKING = "hub_erp.shipping.scan.skip_tracking";
	const STILL_SHORT = "hub_erp.shipping.scan.still_short";

	hub_erp.pack_finish.attach = function (plug) {
		const in_flow = (frm) => Boolean(plug.in_flow(frm.doc));
		const focus = (frm, field) => frm.get_field(field)?.$input?.focus();
		const alert = (message, indicator) => frappe.show_alert({ message, indicator });
		const args = (more) => ({ ...plug.server_args, ...more });

		// The form object is the same for every Delivery Note, so what it remembers is kept for one note by name.
		const pack = (frm) => {
			if (frm._hub_erp_pack?.name !== frm.doc.name) frm._hub_erp_pack = { name: frm.doc.name, no_tracking: false, finishing: false };
			return frm._hub_erp_pack;
		};

		const waits_for_hand_over = (frm) => Boolean(plug.waits_for_hand_over?.(frm.doc));

		// The server has told which lines are short: finish, or send the cursor where the next scan goes.
		function after_answer(frm, short) {
			if (waits_for_hand_over(frm)) {
				if (short.length) return focus(frm, plug.part_field);

				return alert(__("Packed. Press Hand over when the buyer collects it."), "green");
			}

			const finished = hub_erp.pack_finish.is_finished({
				short,
				tracking: frm.doc[plug.number_field],
				no_tracking: pack(frm).no_tracking,
			});
			if (finished) return finish(frm);

			focus(frm, short.length ? plug.part_field : plug.tracking_field);
		}

		function finish(frm) {
			const state = pack(frm);
			if (state.finishing) return Promise.resolve();

			state.finishing = true;
			// No question to answer: `check_scanned` on the server is the check.
			const submit = plug.finish
				? plug.finish(frm, { no_tracking: state.no_tracking })
				: frm.save("Submit").then(() => alert(__("Done. Scan the next sheet."), "green"));
			return submit.catch(() => {}).finally(() => (state.finishing = false));
		}

		// What the server answers to a tracking scan, to the "No tracking" code and to the button.
		function take(frm, answer) {
			if (answer.open_sheet) return hub_erp.part_scan.open_sheet(frm, answer.open_sheet);

			if (answer.tracking) {
				frm.doc[plug.number_field] = answer.tracking;
				frm.refresh_field(plug.number_field);
				alert(__("Tracking number {0} saved.", [answer.tracking]), "green");
			} else {
				pack(frm).no_tracking = true;
				if (answer.short.length) alert(__("No tracking. Scan the rest of the parts to finish."), "orange");
			}

			return after_answer(frm, answer.short);
		}

		function skip_tracking(frm) {
			return hub_erp.part_scan
				.enqueue(frm, () => hub_erp.part_scan.call(SKIP_TRACKING, args({ name: frm.doc.name })))
				.then((answer) => take(frm, answer), () => focus(frm, plug.part_field));
		}

		// Which lines need a scan is the server's rule (a service needs none), so the server says which are still short.
		// `part_scan.js` has put the cursor in Scan Part already; a note with nothing left to scan moves it on. A refusal
		// (the user may only read the note) leaves it there, with no message.
		function place_cursor(frm) {
			const { name } = frm.doc;
			frappe.call({
				method: STILL_SHORT,
				args: args({ name }),
				silent: true,
				callback: ({ message }) => {
					if (frm.doc.name === name && !message.short.length && !frm.doc[plug.number_field]) {
						focus(frm, plug.tracking_field);
					}
				},
				error: () => {},
			});
		}

		function show_carrier(frm) {
			if (!in_flow(frm)) return;

			const carrier = frm.doc[plug.carrier_name_field] || frm.doc[plug.carrier_field];
			frm.set_df_property(
				plug.tracking_field,
				"description",
				carrier
					? __("Transporter: {0}", [carrier])
					: plug.no_carrier_message || __("No Transporter yet. Choose it in Transporter Info.")
			);
		}

		frappe.ui.form.on(plug.doctype, {
			[plug.tracking_field](frm) {
				if (!in_flow(frm)) return;

				const text = (frm.doc[plug.tracking_field] || "").trim();
				frm.doc[plug.tracking_field] = "";
				frm.refresh_field(plug.tracking_field);
				if (!text) return;

				return hub_erp.part_scan
					.enqueue(frm, () => hub_erp.part_scan.call(SCAN_TRACKING, args({ name: frm.doc.name, text })))
					.then((answer) => take(frm, answer), () => focus(frm, plug.tracking_field));
			},

			[plug.carrier_field]: show_carrier,
		});

		return {
			refresh(frm) {
				if (!in_flow(frm)) return;

				show_carrier(frm);
				place_cursor(frm);
				if (!waits_for_hand_over(frm)) {
					frm.add_custom_button(__("Finish without tracking"), () => skip_tracking(frm));
				}
			},
			after_save: (frm, answer) => after_answer(frm, answer.short),
			skip_tracking,
		};
	};
})();
