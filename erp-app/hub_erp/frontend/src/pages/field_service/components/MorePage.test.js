import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

import { mountWith } from "../../../shared/test-support.js";
import { setTheme } from "../lib/theme.js";
import { moneyHost } from "../test-support.js";
import MorePage from "./MorePage.vue";

afterEach(() => setTheme("Light"));

describe("More", () => {
	it("names the company and the person, and a contractor user's only row is Log out", async () => {
		const host = moneyHost();
		const wrapper = await mountWith(MorePage, host);

		expect(wrapper.get("[data-who]").text()).toContain("Acme Fitness");
		expect(wrapper.get("[data-who]").text()).toContain("Dan Reyes");
		expect(wrapper.findAll("[data-row]").map((row) => row.attributes("data-row"))).toEqual(["Log out"]);
	});

	it("logs out and goes to the login page", async () => {
		const host = moneyHost();
		host.request.mockResolvedValue(undefined);
		const wrapper = await mountWith(MorePage, host);

		await wrapper.get('[data-row="Log out"]').trigger("click");
		await flushPromises();

		expect(host.request).toHaveBeenCalledWith("logout");
		expect(host.go).toHaveBeenCalledWith("/login");
	});

	it("holds Apps and Theme too for a desk user, as the brand button does", async () => {
		const host = moneyHost({}, { boot: { is_desk_user: true } });
		host.request.mockImplementation(async (method) => {
			if (method === "frappe.apps.get_apps") return [{ title: "Helpdesk", logo: "/hd.svg", route: "/helpdesk" }];
			throw new Error(`no answer for ${method}`);
		});
		const wrapper = await mountWith(MorePage, host);

		const rows = wrapper.findAll("[data-row]").map((row) => row.attributes("data-row"));
		expect(rows).toEqual(["ERP", "Helpdesk", "Light", "Dark", "Automatic", "Log out"]);
		expect(wrapper.get('[data-row="Light"]').attributes("data-selected")).toBe("yes");

		await wrapper.get('[data-row="Helpdesk"]').trigger("click");
		expect(host.go).toHaveBeenCalledWith("/helpdesk");
	});
});
