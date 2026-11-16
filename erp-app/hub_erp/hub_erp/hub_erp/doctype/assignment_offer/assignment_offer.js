// License: MIT
// The Assignment Offer form (a contractor's offer): Accept and Decline for staff who heard the contractor's answer by phone or another way. They
// run the same answer as the contractor's links (service/contractors/offers.py `answer_by_staff`), so an offer that is
// answered, closed or past its reply time refuses them. Withdraw takes an open offer back (`withdraw_by_staff`); the visit then
// needs a person. Change Hours sets the hours the offer estimates (`set_estimate_hours`), which the contractor's pay and the
// Purchase Order of its Accept use.
// An answer changes the offer, its visit (Task) and, for an Accept, the Purchase Order it makes.
const OFFER_CHANGES = ["Assignment Offer", "Task", "Purchase Order"];

frappe.ui.form.on("Assignment Offer", {
	refresh(frm) {
		// Only a contractor's offer has these buttons for now: a Supplier is the one party type the app offers to.
		if (frm.doc.status !== "Offered" || frm.doc.party_type !== "Supplier") return;
		const answer = (accepted) =>
			hub_erp.data
				.act("hub_erp.service.contractors.offers.answer_by_staff", { offer: frm.doc.name, accepted: accepted ? 1 : 0 }, { clears: OFFER_CHANGES })
				.then(() => frm.reload_doc());
		frm.add_custom_button(__("Accept"), () => answer(true)).addClass("btn-primary");
		frm.add_custom_button(__("Decline"), () =>
			frappe.confirm(__("Decline the job for {0}? The rule offers it to the next contractor, or the visit needs a person.", [frm.doc.party]), () => answer(false))
		);
		frm.add_custom_button(__("Withdraw"), () =>
			frappe.confirm(__("Withdraw the offer to {0}? The visit goes on the Needs a Person list.", [frm.doc.party]), () =>
				hub_erp.data
					.act("hub_erp.service.contractors.offers.withdraw_by_staff", { offer: frm.doc.name }, { clears: OFFER_CHANGES })
					.then(() => frm.reload_doc())
			)
		);
		frm.add_custom_button(__("Change Hours"), () =>
			frappe.prompt(
				{ fieldname: "hours", fieldtype: "Float", label: __("Estimated Hours"), reqd: 1, default: frm.doc.estimate_hours },
				({ hours }) =>
					hub_erp.data
						.act("hub_erp.service.contractors.offers.set_estimate_hours", { offer: frm.doc.name, hours }, { clears: ["Assignment Offer"] })
						.then(() => frm.reload_doc()),
				__("Change Estimated Hours"),
				__("Change")
			)
		);
	},
});
