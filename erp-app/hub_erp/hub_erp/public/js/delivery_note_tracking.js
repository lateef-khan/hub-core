// License: MIT
// The Tracking card of the Delivery Note form (hooks.py `doctype_js`, after form_section.js): the live status of the note's
// tracking number (Transport Receipt No, `lr_no`), asked of `hub_erp.shipping.tracking.api.track` each time the form opens.
// It is a framework UI kit app (frontend/src/pages/tracking_card/, built into public/frontend/tracking_card/ by `bench build`),
// placed by `hub_erp.service.place_section` as the first section of the form. A note with no tracking number has no card.
// Nothing is saved on the note (docs/erp-app/tracking/index.md).

const TRACKING_API = "hub_erp.shipping.tracking.api.track";
const TRACKING_BUNDLE = "/assets/hub_erp/frontend/tracking_card/";
const TRACKING_HOLDER = "hub-tracking-holder";

frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		return show_tracking_card(frm);
	},
});

// Each refresh takes a draw number; a card is drawn only for the latest one, since the app's script may load after the form has
// refreshed again or turned to another note. The card of an earlier draw is taken down first.
function show_tracking_card(frm) {
	const draw = (frm.hub_tracking_draw || 0) + 1;
	frm.hub_tracking_draw = draw;
	drop_tracking_card(frm);
	const tracking_number = (frm.doc.lr_no || "").trim();
	if (!tracking_number) return Promise.resolve();

	const carrier = frm.doc.transporter || "";
	return frappe.require([`${TRACKING_BUNDLE}tracking_card.css`, `${TRACKING_BUNDLE}tracking_card.js`]).then(() => {
		if (frm.hub_tracking_draw !== draw) return;

		hub_erp.service.place_section(frm, TRACKING_HOLDER, __("Tracking"), '<div class="hub-tracking-card"></div>', { first: true });
		const host = frm.wrapper.querySelector(`.${TRACKING_HOLDER} .hub-tracking-card`);
		frm.hub_tracking = hub_erp.tracking_card.mount(
			host,
			{ trackingNumber: tracking_number, carrier },
			{
				// The card shows a refusal in place, so Desk opens no dialog for it.
				call: (args) => hub_erp.data.read(frm.doctype, TRACKING_API, args, { type: "GET", silent: true }),
				formatDate: (day) => frappe.datetime.str_to_user(day),
				formatDateTime: (time) => frappe.datetime.str_to_user(time),
			}
		);
	});
}

function drop_tracking_card(frm) {
	frm.hub_tracking?.destroy();
	frm.layout?.wrapper.find(`.${TRACKING_HOLDER}`).remove();
	frm.hub_tracking = null;
}
