// Fakes of what the Desk page gives the app (context.js), for the component tests.
import { flushPromises, mount } from "@vue/test-utils";
import { vi } from "vitest";

import { HOST } from "./context.js";

export function memoryStorage() {
	const items = {};
	return {
		getItem: (key) => (key in items ? items[key] : null),
		setItem: (key, value) => {
			items[key] = value;
		},
		removeItem: (key) => {
			delete items[key];
		},
	};
}

// `answers` maps a call's name to what it returns, or to a function of its arguments. A call with no answer fails.
export function fakeHost(answers = {}, extra = {}) {
	const calls = [];
	const host = {
		calls,
		call: vi.fn(async (method, args) => {
			calls.push(method);
			if (!(method in answers)) throw new Error(`no answer for ${method}`);
			const answer = answers[method];
			return typeof answer === "function" ? answer(args) : answer;
		}),
		open: vi.fn(),
		go: vi.fn(),
		user: "dan@example.com",
		storage: memoryStorage(),
		now: () => 0,
		...extra,
	};
	return host;
}

export async function mountWith(component, host, props = {}) {
	const wrapper = mount(component, { props, global: { provide: { [HOST]: host } }, attachTo: document.body });
	await flushPromises();
	return wrapper;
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
		parts_covered: 1,
		labor_covered: 0,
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
