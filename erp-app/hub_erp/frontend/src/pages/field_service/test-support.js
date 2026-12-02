// The fixture of the job screens: the shape `phone_visit.get_visit` returns, and a router like the page's, on memory.
import { createMemoryHistory, createRouter } from "vue-router";

import { routes } from "./routes.js";

export async function routerAt(path = "/") {
	const router = createRouter({ history: createMemoryHistory("/field-service"), routes });
	router.push(path);
	await router.isReady();
	return router;
}

export function visitOf(values = {}) {
	return {
		name: "TASK-1",
		subject: "Service visit SER-WRN-1",
		status: "Open",
		exp_start_date: "2026-10-22 09:00:00",
		exp_end_date: "2026-10-22 11:00:00",
		customer: "Jane Alvarez",
		customer_name: "Jane Alvarez",
		phone: "+1 512 555 0142",
		tel: "+15125550142",
		address: "418 Barton Springs Rd, Austin, TX 78704",
		maps_url: "https://www.google.com/maps/dir/?api=1&destination=418%20Barton%20Springs%20Rd",
		lat: 30.261,
		lng: -97.7514,
		label: "Jane Alvarez",
		serial_no: "F85-JA-0001",
		item_code: "F85",
		item_name: "SOLE F85 Treadmill",
		warranty_claim: "SER-WRN-1",
		components: [
			{ component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 },
			{ component: "Motor", covered: 0, covered_until: "2026-01-01", lifetime: 0 },
		],
		problem: "The belt slips under load.",
		parts: [
			{ action: "Add", item_code: "BELT-F85", item_name: "Running belt F85", qty: 1, covered: 1, this_visit: false },
			{ action: "Remove", item_code: "BELT-F85", item_name: "Running belt F85", qty: 1, covered: 0, this_visit: false },
		],
		hours_logged: 0,
		completion_status: "",
		completion_statuses: ["Partially Completed", "Fully Completed"],
		work_done: null,
		signed_by: null,
		signed: false,
		is_done: false,
		can_write: true,
		...values,
	};
}

// The shape `contractors/portal.get_visit` returns: a contractor user's job.
export function contractorJobOf(values = {}) {
	return {
		name: "TASK-1",
		subject: "Service visit SER-WRN-1",
		status: "Open",
		exp_start_date: "2026-10-22 09:00:00",
		exp_end_date: "2026-10-22 11:00:00",
		company: "Acme Repair",
		customer_name: "Jane Alvarez",
		phone: "+1 512 555 0142",
		tel: "+15125550142",
		address: "418 Barton Springs Rd, Austin, TX 78704",
		maps_url: "https://www.google.com/maps/dir/?api=1&destination=418%20Barton%20Springs%20Rd",
		lat: 30.261,
		lng: -97.7514,
		label: "Jane Alvarez",
		serial_no: "F85-JA-0001",
		item_code: "F85",
		item_name: "SOLE F85 Treadmill",
		problem: "The belt slips under load.",
		parts: [
			{ name: "row-1", action: "Add", item_code: "BELT-F85", item_name: "Running belt F85", qty: 1, installed: 0 },
			{ name: "row-2", action: "Remove", item_code: "BELT-F85", item_name: "Running belt F85", qty: 1, installed: 0 },
		],
		completion_status: null,
		completion_statuses: ["Partially Completed", "Fully Completed"],
		work_done: null,
		hours: null,
		other_parts_used: null,
		signed_by: null,
		signed: false,
		customer_not_present: 0,
		not_present_reason: null,
		photos: [],
		max_photos: 10,
		show_hours: true,
		details_hidden: false,
		is_done: false,
		can_finish: true,
		...values,
	};
}

// The shape `contractors/offer_portal.my_offers` returns: one open offer, as the offer email shows the job (no customer).
export function offerOf(values = {}) {
	return {
		name: "OFFER-1",
		company: "Acme Repair",
		task: "TASK-1",
		subject: "Service visit SER-WRN-1",
		item_name: "SOLE F85 Treadmill",
		postal_code: "78704",
		problem: "The belt slips under load.",
		exp_start_date: "2026-11-10",
		exp_end_date: null,
		visit_by: "2026-11-10",
		reply_by: "2026-11-05 09:00:00",
		estimate: "$142.50",
		estimate_basis: "1.5 h × $95.00",
		...values,
	};
}

// The framework's `__` puts its arguments in the {0}, {1} of the text; the tests read the sentence the person reads.
export function installTranslation() {
	globalThis.__ = (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]);
}

export function removeTranslation() {
	delete globalThis.__;
}
