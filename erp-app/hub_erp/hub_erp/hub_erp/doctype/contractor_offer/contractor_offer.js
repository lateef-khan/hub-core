// License: MIT
// The Contractor Offer form: Accept and Decline for staff who heard the contractor's answer by phone or another way. They
// run the same answer as the contractor's links (service/contractors/offers.py `answer_by_staff`), so an offer that is
// answered, closed or past its reply time refuses them.
frappe.ui.form.on("Contractor Offer", {
	refresh(frm) {
		if (frm.doc.status !== "Offered") return;
		const answer = (accepted) =>
			frappe
				.xcall("hub_erp.service.contractors.offers.answer_by_staff", { offer: frm.doc.name, accepted: accepted ? 1 : 0 })
				.then(() => frm.reload_doc());
		frm.add_custom_button(__("Accept"), () => answer(true)).addClass("btn-primary");
		frm.add_custom_button(__("Decline"), () =>
			frappe.confirm(__("Decline the job for {0}? The visit goes to the next contractor.", [frm.doc.contractor]), () => answer(false))
		);
	},
});
