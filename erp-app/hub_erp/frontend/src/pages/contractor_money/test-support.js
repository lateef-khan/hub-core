// The fixture of the money screens: a router like the page's, on memory, a host that answers the money calls, and the shape of
// each answer of `contractors/money.py`.
import { vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { fakeHost } from "../../shared/test-support.js";
import { routes } from "./routes.js";

export async function routerAt(path = "/purchase-orders") {
	const router = createRouter({ history: createMemoryHistory(), routes });
	router.push(path);
	await router.isReady();
	return router;
}

// A contractor user's host that answers the money calls (`contractors/money.py`) by their short names, as the page makes them
// through `request`. `answers` maps a name to what it returns, or to a function of its arguments. A call with no answer fails.
export const MONEY_API = "hub_erp.service.contractors.money";

export function moneyHost(answers = {}, extra = {}) {
	const host = fakeHost({}, extra);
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

// The shape `money.get_order` returns.
export function orderPageOf(values = {}) {
	return {
		name: "PO-00031",
		status: "Completed",
		transaction_date: "2026-10-10",
		amount: 145,
		per_billed: 100,
		currency: "USD",
		lines: [
			{ item_name: "Visit fee", qty: 1, rate: 85, amount: 85 },
			{ item_name: "Labor hour", qty: 1, rate: 60, amount: 60 },
		],
		job: { task: "TASK-361", customer_name: "Ann Cole", unit: "Treadmill TR-50", visit_day: "2026-10-12" },
		invoices: ["PINV-00082"],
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
