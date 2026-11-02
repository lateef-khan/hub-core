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
