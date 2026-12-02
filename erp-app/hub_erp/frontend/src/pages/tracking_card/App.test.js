import { flushPromises } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { fakeHost, mountWith } from "../../shared/test-support.js";
import App from "./App.vue";

// Desk writes a user's date as MM-DD-YYYY by default.
const formatDate = (day) => `${day.slice(5, 7)}-${day.slice(8, 10)}-${day.slice(0, 4)}`;
const formatDateTime = (time) => `${formatDate(time.slice(0, 10))} ${time.slice(11, 16)}`;

const LIVE = {
	tracking_number: "1Z999AA10123456784",
	carrier: "ups",
	carrier_name: "UPS",
	status: "in_transit",
	status_text: "Departed facility",
	estimated_delivery: "2026-12-04",
	last_update: { time: "2026-12-02 06:10:00", place: "Louisville, KY, US", description: "Departed facility", status: "in_transit" },
	events: [
		{ time: "2026-12-02 06:10:00", place: "Louisville, KY, US", description: "Departed facility", status: "in_transit" },
		{ time: "2026-12-01 18:00:00", place: "Austin, TX, US", description: "Picked up", status: "in_transit" },
	],
	link: "https://www.ups.com/track?tracknum=1Z999AA10123456784",
	provider: "EasyPost",
	failure: null,
	checked_at: "2026-12-02 09:30:00",
};
const LINK_ONLY = { ...LIVE, status: "unknown", status_text: null, estimated_delivery: null, last_update: null, events: [], provider: null, checked_at: null };

function open(answers, parcel = { trackingNumber: "1Z999AA10123456784", carrier: "" }) {
	const asked = [];
	const host = fakeHost({}, { formatDate, formatDateTime });
	host.call = async (args) => {
		asked.push(args);
		const answer = answers[Math.min(asked.length, answers.length) - 1];
		if (answer instanceof Error) throw answer;
		return answer;
	};
	return mountWith(App, host, parcel).then((wrapper) => ({ wrapper, asked }));
}

describe("the Tracking card", () => {
	it("asks for the note's number when it opens, and shows the carrier, the status, the estimated delivery and the last update", async () => {
		const { wrapper, asked } = await open([LIVE]);

		expect(asked).toEqual([{ tracking_number: "1Z999AA10123456784" }]);
		const text = wrapper.text();
		expect(text).toContain("UPS");
		expect(text).toContain("1Z999AA10123456784");
		expect(text).toContain("In transit");
		expect(text).toContain("Estimated delivery12-04-2026");
		expect(text).toContain("Last update12-02-2026 06:10 · Louisville, KY, US · Departed facility");
	});

	it("passes the note's Transporter as the carrier", async () => {
		const { asked } = await open([LIVE], { trackingNumber: "1Z999AA10123456784", carrier: "SUP-0007" });

		expect(asked).toEqual([{ tracking_number: "1Z999AA10123456784", carrier: "SUP-0007" }]);
	});

	it("opens the carrier's own page in a new tab", async () => {
		const { wrapper } = await open([LIVE]);
		const link = wrapper.find("a");

		expect(link.text()).toBe("Open on UPS");
		expect(link.attributes()).toMatchObject({ href: "https://www.ups.com/track?tracknum=1Z999AA10123456784", target: "_blank", rel: "noopener noreferrer" });
	});

	it("lists every event, newest first, under All events", async () => {
		const { wrapper } = await open([LIVE]);

		expect(wrapper.find("summary").text()).toBe("All events (2)");
		expect(wrapper.findAll("li").map((item) => item.text())).toEqual([
			"Departed facility12-02-2026 06:10 · Louisville, KY, US",
			"Picked up12-01-2026 18:00 · Austin, TX, US",
		]);
	});

	it("asks again for a fresh status when Refresh is pressed, and shows the new one", async () => {
		const { wrapper, asked } = await open([LIVE, { ...LIVE, status: "delivered" }]);

		await wrapper.find("button").trigger("click");
		await flushPromises();

		expect(asked[1]).toEqual({ tracking_number: "1Z999AA10123456784", fresh: 1 });
		expect(wrapper.text()).toContain("Delivered");
	});

	it("says live status is not set up when the answer is the carrier's link only", async () => {
		const { wrapper } = await open([LINK_ONLY]);

		expect(wrapper.text()).toContain("Unknown");
		expect(wrapper.text()).toContain("Live status is not set up for this carrier.");
		expect(wrapper.find("a").attributes("href")).toBe(LINK_ONLY.link);
		expect(wrapper.find("details").exists()).toBe(false);
	});

	it("says the carrier is not known when there is no link either", async () => {
		const { wrapper } = await open([{ ...LINK_ONLY, carrier: null, carrier_name: null, link: null }]);

		expect(wrapper.text()).toContain("The carrier of this tracking number is not known.");
		expect(wrapper.find("a").exists()).toBe(false);
	});

	it("shows the provider's reason when it could not answer", async () => {
		const failure = { code: "not_found", message: "EasyPost has no parcel with this number yet." };
		const { wrapper } = await open([{ ...LINK_ONLY, provider: "EasyPost", failure }]);

		expect(wrapper.text()).toContain("EasyPost has no parcel with this number yet.");
	});

	it("says the status could not be read when the call is refused, and Refresh tries again", async () => {
		const { wrapper } = await open([new Error("refused"), LIVE]);
		expect(wrapper.text()).toContain("The tracking status could not be read.");

		await wrapper.find("button").trigger("click");
		await flushPromises();

		expect(wrapper.text()).not.toContain("could not be read");
		expect(wrapper.text()).toContain("In transit");
	});

	it("shows a place and an event as text, not as markup", async () => {
		const event = { time: "2026-12-02 06:10:00", place: "<b>Hub</b>", description: "<i>Scan</i>", status: "unknown" };
		const { wrapper } = await open([{ ...LIVE, last_update: event, events: [event] }]);

		expect(wrapper.find("li").text()).toContain("<i>Scan</i>");
		expect(wrapper.html()).not.toContain("<b>Hub</b>");
	});
});
