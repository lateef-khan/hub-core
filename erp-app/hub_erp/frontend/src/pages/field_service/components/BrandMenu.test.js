import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { h } from "vue";

import { HOST } from "../../../shared/host.js";
import { fakeHost } from "../../../shared/test-support.js";
import { setTheme } from "../lib/theme.js";
import BrandMenu from "./BrandMenu.vue";

const GET_APPS = "frappe.apps.get_apps";
const SWITCH_THEME = "frappe.core.doctype.user.user.switch_theme";

afterEach(() => {
	setTheme("Light");
});

// frappe-ui's Dropdown opens its rows in a portal on pointer events. This stands in for it: it draws every row, a submenu's rows
// under it, as a button, so a test reads the options the menu gives it and clicks one.
const Dropdown = {
	props: ["options"],
	setup(props, { slots }) {
		const rowsOf = (options) =>
			options.map((option) =>
				option.submenu
					? h("div", { "data-submenu": option.label }, [h("span", option.label), ...rowsOf(option.submenu)])
					: h("button", { "data-row": option.label, "data-selected": option.selected ? "yes" : undefined, onClick: option.onClick }, option.label),
			);
		return () => h("div", [slots.default({ open: false }), ...rowsOf(props.options)]);
	},
};

async function menu(host) {
	const wrapper = mount(BrandMenu, { global: { provide: { [HOST]: host }, stubs: { Dropdown } } });
	await flushPromises();
	return wrapper;
}

const labels = (wrapper) => wrapper.findAll("[data-row], [data-submenu]").map((row) => row.attributes("data-row") || row.attributes("data-submenu"));
const row = (wrapper, label) => wrapper.get(`[data-row="${label}"]`);

describe("the user menu", () => {
	it("has Apps, Theme and Log out for a staff user, and lists the staff screen first in Apps", async () => {
		const host = fakeHost();
		host.request.mockImplementation(async () => [{ name: "crm", title: "CRM", logo: "/crm.svg", route: "/crm" }]);

		const wrapper = await menu(host);

		expect(host.request).toHaveBeenCalledWith(GET_APPS);
		expect(wrapper.find('[data-submenu="Apps"]').exists()).toBe(true);
		expect(wrapper.find('[data-submenu="Theme"]').exists()).toBe(true);
		expect(labels(wrapper)).toEqual(["Apps", "ERP", "CRM", "Theme", "Light", "Dark", "Automatic", "Log out"]);
	});

	it("opens an app in the same tab", async () => {
		const host = fakeHost();
		host.request.mockImplementation(async () => [{ name: "crm", title: "CRM", logo: "/crm.svg", route: "/crm" }]);
		const wrapper = await menu(host);

		await row(wrapper, "ERP").trigger("click");
		await row(wrapper, "CRM").trigger("click");

		expect(host.go.mock.calls).toEqual([["/desk"], ["/crm"]]);
	});

	it("keeps the staff screen in Apps when the apps could not be read", async () => {
		const host = fakeHost();

		const wrapper = await menu(host);

		expect(labels(wrapper)).toContain("ERP");
	});

	it("has only Log out for a person who is not staff, and does not ask for the apps", async () => {
		const host = fakeHost();
		host.boot.is_desk_user = false;

		const wrapper = await menu(host);

		expect(labels(wrapper)).toEqual(["Log out"]);
		expect(host.request).not.toHaveBeenCalled();
	});

	it("signs out, then goes to the login page", async () => {
		const host = fakeHost();
		host.boot.is_desk_user = false;
		host.request.mockImplementation(async () => null);
		const wrapper = await menu(host);

		await row(wrapper, "Log out").trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith("logout");
		expect(host.go).toHaveBeenCalledWith("/login");
	});
});

describe("the theme choice", () => {
	it("marks the theme the user has now", async () => {
		setTheme("Automatic");
		const host = fakeHost();
		host.request.mockImplementation(async () => []);

		const wrapper = await menu(host);

		expect(row(wrapper, "Automatic").attributes("data-selected")).toBe("yes");
		expect(row(wrapper, "Dark").attributes("data-selected")).toBeUndefined();
	});

	it("changes the page at once and Frappe's own user setting after it", async () => {
		const host = fakeHost();
		host.request.mockImplementation(async () => []);
		const wrapper = await menu(host);

		await row(wrapper, "Dark").trigger("click");
		await flushPromises();

		expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
		expect(host.request).toHaveBeenCalledWith(SWITCH_THEME, { theme: "Dark" });
	});

	it("goes back to the theme it had when Frappe refuses the change", async () => {
		const host = fakeHost();
		host.request.mockImplementation(async (method) => {
			if (method === SWITCH_THEME) throw new Error("refused");
			return [];
		});
		const wrapper = await menu(host);

		await row(wrapper, "Dark").trigger("click");
		await flushPromises();

		expect(document.documentElement.getAttribute("data-theme")).toBe("light");
	});
});
