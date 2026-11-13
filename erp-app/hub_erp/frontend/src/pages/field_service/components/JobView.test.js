import { flushPromises } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { nextTick, ref } from "vue";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { RELOADS } from "../lib/context.js";
import { routerAt, visitOf } from "../test-support.js";
import SignaturePad from "./SignaturePad.vue";
import JobView from "./JobView.vue";

const SIGNATURE = "data:image/png;base64,iVBORw0KGgo=";

const button = (wrapper, label) => wrapper.findAll("button").find((candidate) => candidate.text() === label);
const tabButton = (wrapper, ...labels) => wrapper.findAll("button[role=radio]").find((candidate) => labels.includes(candidate.text()));
const choice = (wrapper, label) => wrapper.findAll("button[role=radio]").find((candidate) => candidate.text() === label);

async function opened(visit = visitOf(), answers = {}, extra = {}, { tab } = {}) {
	const host = fakeHost({ get_visit: visit, ...answers }, extra);
	const router = await routerAt("/TASK-1");
	const wrapper = await mountWith(JobView, host, { task: "TASK-1" }, [router]);
	if (tab) await tabButton(wrapper, ...tab).trigger("click");
	return { host, wrapper, router };
}

// A job's Finish tab (Result once it is done): the timer and the form.
const openedFinish = (visit, answers, extra) => opened(visit, answers, extra, { tab: ["Finish", "Result"] });

async function fillFinish(wrapper, { how = "Done", work = "Replaced the belt", signer = "Jane Alvarez", sign = true } = {}) {
	await choice(wrapper, how).trigger("click");
	await wrapper.get("textarea").setValue(work);
	await wrapper.get("input").setValue(signer);
	if (sign) wrapper.findComponent(SignaturePad).vm.$emit("update:modelValue", SIGNATURE);
	await flushPromises();
}

describe("one visit", () => {
	it("shows who and where, the unit with its coverage, the problem, and the claim's parts", async () => {
		const { wrapper } = await opened();

		const text = wrapper.text();
		expect(text).toContain("Jane Alvarez");
		expect(text).toContain("418 Barton Springs Rd, Austin, TX 78704");
		expect(text).toContain("SOLE F85 Treadmill");
		expect(text).toContain("F85-JA-0001");
		expect(text).toContain("Frame covered");
		expect(text).toContain("Motor not covered");
		expect(text).toContain("The belt slips under load.");
		await tabButton(wrapper, "Parts").trigger("click");
		const parts = wrapper.findAll("[data-part]");
		expect(parts).toHaveLength(2);
		expect(parts[0].text()).toContain("Running belt F85");
		expect(parts[0].text()).toContain("Add");
		expect(parts[0].text()).toContain("Covered");
		expect(parts[1].text()).toContain("Remove");
		expect(parts[1].text()).toContain("Billed");
	});

	it("calls the customer on a tap on Call, and opens the directions on Navigate", async () => {
		const { host, wrapper } = await opened();

		await button(wrapper, "Call").trigger("click");
		await button(wrapper, "Navigate").trigger("click");

		expect(host.go.mock.calls).toEqual([
			["tel:+15125550142"],
			["https://www.google.com/maps/dir/?api=1&destination=418%20Barton%20Springs%20Rd", { newTab: true }],
		]);
	});

	it("turns Call and Navigate off when the customer has no phone or address, and says why", async () => {
		const { wrapper } = await opened(visitOf({ tel: null, phone: null, address: null, maps_url: null }));

		expect(button(wrapper, "Call").attributes("disabled")).toBeDefined();
		expect(button(wrapper, "Navigate").attributes("disabled")).toBeDefined();
		expect(wrapper.text()).toContain("The phone or the address is missing on the customer.");
	});

	it("goes back to the list", async () => {
		const { router, wrapper } = await opened();

		await button(wrapper, "Back to jobs").trigger("click");
		await flushPromises();

		expect(router.currentRoute.value.name).toBe("jobs");
	});

	it("opens the parts and the finish form in their own tabs", async () => {
		const { wrapper } = await opened();
		expect(wrapper.find("[data-part]").exists()).toBe(false);
		expect(wrapper.find("[data-finish]").exists()).toBe(false);

		await tabButton(wrapper, "Parts").trigger("click");
		expect(wrapper.findAll("[data-part]")).toHaveLength(2);

		await tabButton(wrapper, "Finish").trigger("click");
		expect(wrapper.find("[data-finish]").exists()).toBe(true);
		expect(wrapper.find("[data-part]").exists()).toBe(false);
	});

	it("says so when the claim has no parts", async () => {
		const { wrapper } = await opened(visitOf({ parts: [] }), {}, {}, { tab: ["Parts"] });
		expect(wrapper.get("[data-no-parts]").text()).toBe("No parts on this job.");
	});

	it("says the visit did not load, and loads it again on Try again", async () => {
		let attempts = 0;
		const { wrapper } = await opened(undefined, {
			get_visit: () => {
				attempts += 1;
				if (attempts === 1) throw new Error("offline");
				return visitOf();
			},
		});
		expect(wrapper.text()).toContain("This job did not load.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("Jane Alvarez");
	});
});

describe("completing a visit", () => {
	it("keeps Complete job off until the technician says how the visit ended", async () => {
		const { wrapper } = await openedFinish();
		expect(button(wrapper, "Complete job").attributes("disabled")).toBeDefined();

		await choice(wrapper, "Done").trigger("click");

		expect(button(wrapper, "Complete job").attributes("disabled")).toBeUndefined();
		expect(wrapper.text()).toContain("The warranty claim and its case are closed.");
	});

	it("says that a visit that needs another visit leaves the claim open", async () => {
		const { wrapper } = await openedFinish();
		await choice(wrapper, "Needs another visit").trigger("click");
		expect(wrapper.text()).toContain("The warranty claim stays open for the next visit.");
	});

	it("sends what the Task form writes: how it ended, Work Done, who signed, and the signature", async () => {
		const completed = visitOf({ status: "Completed", completion_status: "Fully Completed", work_done: "Replaced the belt", signed_by: "Jane Alvarez", signed: true, is_done: true });
		const { host, wrapper } = await openedFinish(undefined, { complete_visit: completed });
		await fillFinish(wrapper);

		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("complete_visit", {
			task: "TASK-1",
			completion_status: "Fully Completed",
			work_done: "Replaced the belt",
			signed_by: "Jane Alvarez",
			signature: SIGNATURE,
		});
	});

	it("shows the result, and no form, once the visit is completed", async () => {
		const completed = visitOf({ status: "Completed", completion_status: "Fully Completed", work_done: "Replaced the belt", signed_by: "Jane Alvarez", signed: true, is_done: true });
		const { wrapper } = await openedFinish(undefined, { complete_visit: completed });
		await fillFinish(wrapper);
		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		const result = wrapper.get("[data-result]");
		expect(result.text()).toContain("Fully Completed");
		expect(result.text()).toContain("Replaced the belt");
		expect(result.text()).toContain("Signed by Jane Alvarez");
		expect(wrapper.find("[data-finish]").exists()).toBe(false);
		expect(button(wrapper, "Start timer")).toBeUndefined();
	});

	it("keeps what was typed and says so when the visit could not be completed", async () => {
		const { wrapper } = await openedFinish(undefined, {
			complete_visit: () => {
				throw new Error("offline");
			},
		});
		await fillFinish(wrapper);

		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("The job was not completed. Check the connection and try again.");
		expect(wrapper.get("textarea").element.value).toBe("Replaced the belt");
		expect(button(wrapper, "Complete job").attributes("disabled")).toBeUndefined();
	});

	it("opens a finished visit as read only, with the timer's button gone", async () => {
		const { wrapper } = await openedFinish(visitOf({ status: "Completed", completion_status: "Partially Completed", is_done: true, work_done: "Ordered a part" }));

		expect(wrapper.find("[data-finish]").exists()).toBe(false);
		expect(wrapper.get("[data-result]").text()).toContain("Partially Completed");
		expect(button(wrapper, "Start timer")).toBeUndefined();
	});

	it("does not let a person who may not write the Task start the timer or complete it", async () => {
		const { wrapper } = await openedFinish(visitOf({ can_write: false }));
		await choice(wrapper, "Done").trigger("click");

		expect(button(wrapper, "Start timer").attributes("disabled")).toBeDefined();
		expect(button(wrapper, "Complete job").attributes("disabled")).toBeDefined();
	});
});

describe("the timer", () => {
	it("starts the visit on the server, then counts, and shows Stop timer", async () => {
		let now = 1_000;
		const { host, wrapper } = await openedFinish(undefined, { start_visit: { status: "Working", started_at: "2026-10-22T02:16:00" } }, { now: () => now });

		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();
		now = 66_000;
		await new Promise((resolve) => setTimeout(resolve, 1100));

		expect(host.call).toHaveBeenCalledWith("start_visit", { task: "TASK-1" });
		expect(button(wrapper, "Stop timer")).toBeDefined();
		expect(wrapper.get("[data-timer]").text()).toBe("0:01:05");

		await tabButton(wrapper, "Details").trigger("click");
		expect(wrapper.text()).toContain("Working");
	});

	it("writes the time to a Timesheet on Stop timer, with the server's start, and shows the hours logged", async () => {
		const { host, wrapper } = await openedFinish(undefined, {
			start_visit: { status: "Working", started_at: "2026-10-22T02:16:00" },
			log_time: { timesheet: "TS-1", hours: 1.5, hours_logged: 1.5 },
		});
		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();

		await button(wrapper, "Stop timer").trigger("click");
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("log_time", { task: "TASK-1", started_at: "2026-10-22T02:16:00" });
		expect(button(wrapper, "Start timer")).toBeDefined();
		expect(wrapper.text()).toContain("Logged on this job: 1.5 h");
	});

	it("is still running when the visit is opened again, from the same storage", async () => {
		const first = await openedFinish(undefined, { start_visit: { status: "Working", started_at: "2026-10-22T02:16:00" } });
		await button(first.wrapper, "Start timer").trigger("click");
		await flushPromises();
		first.wrapper.unmount();

		const again = fakeHost({ get_visit: visitOf({ status: "Working" }) }, { storage: first.host.storage });
		const wrapper = await mountWith(JobView, again, { task: "TASK-1" }, [await routerAt("/TASK-1")]);
		await tabButton(wrapper, "Finish").trigger("click");
		await new Promise((resolve) => setTimeout(resolve, 20));

		expect(button(wrapper, "Stop timer")).toBeDefined();
	});

	it("is written to the Timesheet before the visit is completed, so a running timer is not lost", async () => {
		const completed = visitOf({ status: "Completed", completion_status: "Fully Completed", is_done: true });
		const { host, wrapper } = await openedFinish(undefined, {
			start_visit: { status: "Working", started_at: "2026-10-22T02:16:00" },
			log_time: { timesheet: "TS-1", hours: 1, hours_logged: 1 },
			complete_visit: completed,
		});
		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();
		await fillFinish(wrapper);

		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(host.calls).toEqual(["get_visit", "start_visit", "log_time", "complete_visit"]);
	});

	it("does not complete the visit when its time could not be written", async () => {
		const { host, wrapper } = await openedFinish(undefined, {
			start_visit: { status: "Working", started_at: "2026-10-22T02:16:00" },
			log_time: () => {
				throw new Error("offline");
			},
		});
		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();
		await fillFinish(wrapper);

		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(host.calls).not.toContain("complete_visit");
		expect(wrapper.text()).toContain("The job was not completed.");
	});

	it("lets a timer the server refuses be discarded, and the visit then completes", async () => {
		const completed = visitOf({ status: "Completed", completion_status: "Fully Completed", is_done: true });
		const { host, wrapper } = await openedFinish(undefined, {
			start_visit: { status: "Working", started_at: "2026-10-20T02:16:00" },
			log_time: () => {
				throw new Error("One timer cannot be longer than 24 hours.");
			},
			complete_visit: completed,
		});
		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();

		await button(wrapper, "Stop timer").trigger("click");
		await flushPromises();
		expect(wrapper.text()).toContain("The time was not written. Try again, or discard the timer and ask the office to add the time.");

		// On a phone the whole message must show, not one line cut short.
		const message = wrapper.findAll("[role=alert] [data-slot]").find((el) => el.text().includes("ask the office"));
		expect(message.classes()).not.toContain("truncate");

		await button(wrapper, "Discard timer").trigger("click");
		await flushPromises();
		expect(button(wrapper, "Start timer")).toBeDefined();
		expect(button(wrapper, "Discard timer")).toBeUndefined();
		expect(host.storage.getItem("hub_erp.my_visits.timer.dan@example.com.TASK-1")).toBeNull();

		await fillFinish(wrapper);
		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(host.calls).toEqual(["get_visit", "start_visit", "log_time", "complete_visit"]);
		expect(wrapper.find("[data-result]").exists()).toBe(true);
	});

	it("offers to discard a timer whose time was refused when Complete job tries to write it", async () => {
		const { host, wrapper } = await openedFinish(undefined, {
			start_visit: { status: "Working", started_at: "2026-10-20T02:16:00" },
			log_time: () => {
				throw new Error("One timer cannot be longer than 24 hours.");
			},
		});
		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();
		await fillFinish(wrapper);

		await button(wrapper, "Complete job").trigger("click");
		await flushPromises();

		expect(host.calls).not.toContain("complete_visit");
		expect(wrapper.text()).toContain("The timer's time was not written.");
		expect(button(wrapper, "Discard timer")).toBeDefined();
	});

	it("says so, and keeps Start timer, when the timer did not start", async () => {
		const { wrapper } = await openedFinish(undefined, {
			start_visit: () => {
				throw new Error("offline");
			},
		});

		await button(wrapper, "Start timer").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("The timer did not start. Try again.");
		expect(button(wrapper, "Start timer")).toBeDefined();
		expect(button(wrapper, "Discard timer")).toBeUndefined();
	});

	it("lets a timer still running on a visit completed elsewhere be discarded", async () => {
		const done = visitOf({ status: "Completed", completion_status: "Fully Completed", is_done: true });
		const { host, wrapper } = await openedFinish(done, {}, { now: () => 5_000 });
		host.storage.setItem("hub_erp.my_visits.timer.dan@example.com.TASK-1", JSON.stringify({ startedAt: "2026-10-22T02:16:00", startedMs: 0 }));
		await new Promise((resolve) => setTimeout(resolve, 1100));
		expect(wrapper.get("[data-timer]").text()).toBe("0:00:05");

		await button(wrapper, "Discard timer").trigger("click");
		await flushPromises();

		expect(host.storage.getItem("hub_erp.my_visits.timer.dan@example.com.TASK-1")).toBeNull();
		expect(wrapper.get("[data-timer]").text()).toBe("0:00:00");
		expect(button(wrapper, "Discard timer")).toBeUndefined();
		expect(button(wrapper, "Start timer")).toBeUndefined();
	});
});

describe("Retry on the no-connection bar", () => {
	it("reads the job again and keeps what the technician typed but did not save", async () => {
		const reloads = ref(0);
		const host = fakeHost({ get_visit: visitOf() });
		const router = await routerAt("/TASK-1");
		const wrapper = await mountWith(JobView, host, { task: "TASK-1" }, [router, { install: (app) => app.provide(RELOADS, reloads) }]);
		await tabButton(wrapper, "Finish").trigger("click");
		await fillFinish(wrapper, { sign: false });

		reloads.value += 1;
		await nextTick();
		await flushPromises();

		expect(host.call.mock.calls.filter(([method]) => method === "get_visit")).toHaveLength(2);
		expect(choice(wrapper, "Done").attributes("aria-checked")).toBe("true");
		expect(wrapper.get("textarea").element.value).toBe("Replaced the belt");
		expect(wrapper.get("input").element.value).toBe("Jane Alvarez");
	});
});

describe("a job taken away from the technician", () => {
	it("shows its title and Cancelled, says it was taken away, and has no Call, Navigate or timer", async () => {
		const taken = visitOf({ status: "Cancelled", customer_name: null, phone: null, tel: null, address: null, maps_url: null, serial_no: null, parts: [], components: null, is_done: true, can_write: false, details_hidden: true });
		const { wrapper } = await opened(taken);

		expect(wrapper.get("h1").text()).toBe("Service visit SER-WRN-1");
		expect(wrapper.text()).toContain("Cancelled");
		expect(wrapper.get("[data-taken-away]").text()).toBe("This job was taken away from you.");
		expect(button(wrapper, "Call")).toBeUndefined();
		expect(button(wrapper, "Navigate")).toBeUndefined();
		await tabButton(wrapper, "Finish", "Result").trigger("click");
		expect(button(wrapper, "Start timer")).toBeUndefined();
	});
});
