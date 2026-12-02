// @vitest-environment jsdom
import jQuery from "jquery";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The guest card of /cart (guest_checkout.js) for a shopper: its State / Province box is a drop-down of the country's states by
// name that holds the code (state_list/api.py answers `[{value, label}]`, ISO 3166-2: US-TX Texas, DE-BY Bayern). The card's
// details go to `details.save_details` as the server reads them (shop/guest/details.py `parse_details`).
const $ = jQuery;
const LISTS = {
	"United States": [
		{ value: "NY", label: "New York" },
		{ value: "TX", label: "Texas" },
	],
	Germany: [{ value: "BY", label: "Bayern" }],
};
const FORM = { ready: false, email: "", countries: ["United States", "Germany"], country: "United States", checkout: false };
const settled = () => new Promise((resolve) => setTimeout(resolve, 0));

async function openCard() {
	document.body.innerHTML = '<div class="cart-payment-addresses"></div>';
	const saved = [];
	const ready = [];
	const server = vi.fn(async (method, args) => {
		if (method === "hub_erp.state_list.api.states") return LISTS[args.country] || [];
		if (method.endsWith("details.get_form")) return FORM;
		if (method.endsWith("details.save_details")) saved.push(JSON.parse(args.details));
		return {};
	});
	const attach = vi.fn();
	const hub_erp = { address_autocomplete: { attach } };
	// `frappe.provide` makes the namespace and gives it back, as the framework's does; hub_erp is the page's own object.
	const root = { hub_erp };
	const reload = vi.fn();
	runDeskScript(["state_select.js", "guest_checkout.js"], {
		globals: { $, document, hub_erp, window: { hub_erp, location: { pathname: "/cart", reload } }, sessionStorage: { getItem: () => null } },
		frappe: {
			session: { user: "shopper@guest.invalid" },
			ready: (callback) => ready.push(callback),
			provide: (namespace) => namespace.split(".").reduce((scope, part) => (scope[part] ||= {}), root),
		},
		server,
	});
	ready.forEach((callback) => callback());
	await settled();
	await settled();

	return { saved, attach, card: $(".hub-guest-details") };
}

describe("guest checkout card: State / Province", () => {
	beforeEach(() => {
		document.body.innerHTML = "";
	});

	it("shows the country's states by name in a drop-down that holds the code", async () => {
		const { card } = await openCard();
		const state = card.find("[name='shipping_state']");

		expect(state.is("select")).toBe(true);
		expect(state.find("option").toArray().map((option) => [option.value, option.textContent])).toEqual([
			["", "Choose a state or province"],
			["NY", "New York"],
			["TX", "Texas"],
		]);
	});

	it("sends the code of the state the guest picked, with its country", async () => {
		const { card, saved } = await openCard();
		card.find("[name='email']").val("guest@example.com");
		card.find("[name='full_name']").val("Guest");
		card.find("[name='phone']").val("5125550142");
		card.find("[name='shipping_line1']").val("1 Main St");
		card.find("[name='shipping_city']").val("Austin");
		card.find("[name='shipping_state']").val("TX");

		card.find("button").click();
		await settled();

		expect(saved[0].shipping).toMatchObject({ state: "TX", country: "United States", city: "Austin" });
	});

	it("lists the other country's states after the guest changes the country", async () => {
		const { card } = await openCard();

		card.find("[name='shipping_country']").val("Germany").trigger("change");
		await settled();

		expect(card.find("[name='shipping_state'] option").toArray().map((option) => option.value)).toEqual(["", "BY"]);
	});

	it("fills the state of a picked address by its code, after its country", async () => {
		const { card, attach } = await openCard();
		const screen = attach.mock.calls[0][1];

		screen.set("country", "Germany");
		screen.set("state", "BY");
		await settled();

		expect(card.find("[name='shipping_state']").val()).toBe("BY");
	});
});
