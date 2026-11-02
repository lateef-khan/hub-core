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
		boot: { user: "dan@example.com", full_name: "Dan Reyes", brand_name: "Acme Fitness", brand_logo: "/files/logo.png", is_desk_user: true, desk_theme: "Light", desk: { title: "ERP", logo: "/erp.svg", route: "/desk" } },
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
