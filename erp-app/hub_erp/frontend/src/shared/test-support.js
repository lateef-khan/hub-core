// Fakes of what the Desk page gives the app (host.js), for the component tests of every page.
import { flushPromises, mount } from "@vue/test-utils";
import { vi } from "vitest";

import { HOST } from "./host.js";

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
		request: vi.fn(async () => {
			throw new Error("no answer for request");
		}),
		go: vi.fn(),
		// A desktop browser's (Chrome's reduced User-Agent on Windows).
		userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
		boot: { user: "dan@example.com" },
		user: "dan@example.com",
		storage: memoryStorage(),
		now: () => 0,
		...extra,
	};
	return host;
}

export async function mountWith(component, host, props = {}, plugins = []) {
	const wrapper = mount(component, { props, global: { provide: { [HOST]: host }, plugins }, attachTo: document.body });
	await flushPromises();
	return wrapper;
}

// Desk's `frappe.call` as far as the one door to the server (hub_erp/public/js/data/call.js) uses it, for a test that mounts a
// Desk bundle: spread it into `window.frappe`. `server(method, args)` answers each call (a value or a promise); a rejection is a
// refusal.
export function deskCalls(server) {
	return {
		request: { call: () => {} },
		call: ({ method, args, callback, error }) => {
			Promise.resolve()
				.then(() => server(method, args))
				.then((message) => callback({ message }), error);
			return { fail: () => {}, abort: () => {} };
		},
	};
}
