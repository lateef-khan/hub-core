// The fixture of the job screens: the shape `phone_visit.get_visit` returns, and a router like the page's, on memory.
import { vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { fakeHost } from "../../shared/test-support.js";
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

// A contractor user's host that answers the money calls (`contractors/money.py`) by their short names, as the page makes them
// through `request`. `answers` maps a name to what it returns, or to a function of its arguments. A call with no answer fails.
export const MONEY_API = "hub_erp.service.contractors.money";

export function moneyHost(answers = {}, extra = {}) {
	const { boot, ...rest } = extra;
	const host = fakeHost({}, rest);
	host.boot = { ...host.boot, is_contractor: true, companies: ["Acme Repair"], is_desk_user: false, ...boot };
	host.request = vi.fn(async (method, args) => {
		const name = method.replace(`${MONEY_API}.`, "");
		if (name === method || !(name in answers)) throw new Error(`no answer for ${method}`);
		const answer = answers[name];
		return typeof answer === "function" ? answer(args) : answer;
	});
	return host;
}

// The shape `money.my_orders` returns for one order.
export function orderOf(values = {}) {
	return {
		name: "PO-00042",
		transaction_date: "2026-11-02",
		amount: 145,
		currency: "USD",
		per_billed: 0,
		job: { task: "TASK-1", customer_name: "Dana Ortiz", unit: "Treadmill TR-50", visit_day: "2026-11-03" },
		...values,
	};
}

// The shape `money.my_invoices` returns for one invoice.
export function invoiceOf(values = {}) {
	return {
		name: "PINV-00091",
		posting_date: "2026-10-28",
		due_date: "2026-12-03",
		amount: 175,
		outstanding_amount: 175,
		currency: "USD",
		status: "Unpaid",
		paid_on: null,
		check_no: null,
		job: { task: "TASK-1", customer_name: "Dana Ortiz", unit: "Treadmill TR-50", visit_day: "2026-11-03" },
		...values,
	};
}

// The shape `money.get_invoice` returns.
export function invoicePageOf(values = {}) {
	return {
		name: "PINV-00082",
		status: "Paid",
		posting_date: "2026-10-14",
		due_date: "2026-11-20",
		amount: 145,
		outstanding_amount: 0,
		currency: "USD",
		lines: [
			{ item_name: "Visit fee", qty: 1, rate: 85, amount: 85 },
			{ item_name: "Labor hour", qty: 1, rate: 60, amount: 60 },
		],
		job: { task: "TASK-361", customer_name: "Ann Cole", unit: "Treadmill TR-50", visit_day: "2026-10-12", purchase_order: "PO-00031" },
		payments: [{ payment: "ACC-PAY-2026-00012", paid_on: "2026-10-30", check_no: "10233", amount: 375, also_pays: ["PINV-00080"] }],
		...values,
	};
}

// Frappe's `__` puts its arguments in the {0}, {1} of the text; the tests read the sentence the person reads.
export function installTranslation() {
	globalThis.__ = (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]);
}

export function removeTranslation() {
	delete globalThis.__;
}
