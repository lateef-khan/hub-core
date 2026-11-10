import { flushPromises } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import { contractorJobOf, routerAt } from "../test-support.js";
import ContractorJob from "./ContractorJob.vue";
import SignaturePad from "./SignaturePad.vue";

const SIGNATURE = "data:image/png;base64,iVBORw0KGgo=";

const button = (wrapper, label) => wrapper.findAll("button").find((candidate) => candidate.text() === label);
const tabButton = (wrapper, ...labels) => wrapper.findAll("button[role=radio]").find((candidate) => labels.includes(candidate.text()));

async function opened(job = contractorJobOf(), answers = {}, extra = {}, { tab, companies } = {}) {
	const host = fakeHost({ get_visit: job, ...answers }, { upload: vi.fn(), ...extra });
	host.boot = { ...host.boot, is_desk_user: false, is_contractor: true, companies: companies ?? ["Acme Repair"] };
	const router = await routerAt("/TASK-1");
	const wrapper = await mountWith(ContractorJob, host, { task: "TASK-1" }, [router]);
	if (tab) await tabButton(wrapper, ...tab).trigger("click");
	return { host, wrapper };
}

const openedFinish = (job, answers, extra, options) => opened(job, answers, extra, { tab: ["Finish", "Result"], ...options });

async function fillFinish(wrapper, { how = "Done", work = "Replaced the belt", hours = "1.5", signer = "Jane Alvarez", sign = true } = {}) {
	await tabButton(wrapper, how).trigger("click");
	await wrapper.get("[data-finish] textarea").setValue(work);
	if (hours !== null) await wrapper.get("[data-hours] input, input[data-hours]").setValue(hours);
	await wrapper.get("[data-signature] input:not([type=checkbox])").setValue(signer);
	if (sign) wrapper.findComponent(SignaturePad).vm.$emit("update:modelValue", SIGNATURE);
	await flushPromises();
}

describe("a contractor's job", () => {
	it("asks the contractor API for the job and shows the customer, the address, the unit and the problem", async () => {
		const { host, wrapper } = await opened();

		expect(host.call).toHaveBeenCalledWith("get_visit", { task: "TASK-1" });
		const text = wrapper.text();
		expect(text).toContain("Jane Alvarez");
		expect(text).toContain("418 Barton Springs Rd, Austin, TX 78704");
		expect(text).toContain("SOLE F85 Treadmill");
		expect(text).toContain("F85-JA-0001");
		expect(text).toContain("The belt slips under load.");
		expect(button(wrapper, "Call").attributes("disabled")).toBeUndefined();
	});

	it("calls the customer on a tap on Call, and opens the directions on Navigate", async () => {
		const { host, wrapper } = await opened();

		await button(wrapper, "Call").trigger("click");
		await button(wrapper, "Navigate").trigger("click");

		expect(host.go).toHaveBeenNthCalledWith(1, "tel:+15125550142");
		expect(host.go).toHaveBeenNthCalledWith(2, expect.stringContaining("google.com/maps/dir"), { newTab: true });
	});

	it("opens the job's point in the phone's own map app on Navigate on an Android phone", async () => {
		const android = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36";
		const { host, wrapper } = await opened(contractorJobOf(), {}, { userAgent: android });

		await button(wrapper, "Navigate").trigger("click");

		expect(host.go).toHaveBeenCalledWith("geo:0,0?q=30.261,-97.7514(Jane%20Alvarez)", { newTab: false });
	});

	it("names the company only for a person who works for more than one", async () => {
		const one = await opened();
		const two = await opened(contractorJobOf(), {}, {}, { companies: ["Acme Repair", "Bolt Service"] });

		expect(one.wrapper.find("[data-company]").exists()).toBe(false);
		expect(two.wrapper.get("[data-company]").text()).toBe("Acme Repair");
	});

	it("shows no customer name, phone, address, Call or Navigate for a job that is finished or cancelled", async () => {
		const job = contractorJobOf({ status: "Cancelled", customer_name: null, phone: null, tel: null, address: null, maps_url: null, details_hidden: true, is_done: true, can_finish: false });
		const { wrapper } = await opened(job);

		expect(wrapper.get("h1").text()).toBe("Service visit SER-WRN-1");
		expect(wrapper.find("[data-hidden]").exists()).toBe(true);
		expect(button(wrapper, "Call")).toBeUndefined();
		expect(button(wrapper, "Navigate")).toBeUndefined();
		expect(wrapper.text()).not.toContain("Jane Alvarez");
	});

	it("says it could not load the job, and tries again", async () => {
		let answers = 0;
		const { wrapper } = await opened(undefined, {
			get_visit: () => {
				if (!answers++) throw new Error("offline");
				return contractorJobOf();
			},
		});
		expect(wrapper.text()).toContain("This job did not load.");

		await button(wrapper, "Try again").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("Jane Alvarez");
	});
});

describe("the day of the visit", () => {
	it("starts on the day the job is planned for, and saves the day the contractor picks, then says the office sees it", async () => {
		const planned = contractorJobOf({ exp_start_date: "2026-11-12" });
		const { host, wrapper } = await opened(contractorJobOf({ exp_start_date: "2026-11-10" }), { plan_visit: planned });
		expect(wrapper.get("[data-day] input, input[data-day]").element.value).toBe("2026-11-10");

		await wrapper.get("[data-day] input, input[data-day]").setValue("2026-11-12");
		await button(wrapper, "Save day").trigger("click");
		await flushPromises();

		expect(host.call).toHaveBeenCalledWith("plan_visit", { task: "TASK-1", day: "2026-11-12" });
		expect(wrapper.get("[data-day-saved]").text()).toBe("The office sees this day.");
	});

	it("is empty for a job with no day, and Save day waits for one", async () => {
		const { wrapper } = await opened(contractorJobOf({ exp_start_date: null }));

		expect(wrapper.get("[data-day] input, input[data-day]").element.value).toBe("");
		expect(button(wrapper, "Save day").attributes("disabled")).toBeDefined();
	});

	it("says the day was not saved when the server refuses it", async () => {
		const { wrapper } = await opened(undefined, {
			plan_visit: () => {
				throw new Error("past");
			},
		});

		await button(wrapper, "Save day").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("The day was not saved.");
		expect(wrapper.find("[data-day-saved]").exists()).toBe(false);
	});

	it("is not there for a job that is finished", async () => {
		const job = contractorJobOf({ status: "Completed", is_done: true, can_finish: false, details_hidden: true });
		const { wrapper } = await opened(job);

		expect(wrapper.find("[data-plan]").exists()).toBe(false);
	});
});

describe("the parts of a job", () => {
	it("lists the claim's parts with an Installed tick each, and nothing about what is covered", async () => {
		const { wrapper } = await opened(undefined, {}, {}, { tab: ["Parts"] });

		const parts = wrapper.findAll("[data-part]");
		expect(parts).toHaveLength(2);
		expect(parts[0].text()).toContain("Running belt F85");
		expect(parts[0].text()).toContain("Installed");
		expect(wrapper.text()).not.toMatch(/Covered|Billed/);
		expect(parts[0].get("input[type=checkbox]").element.checked).toBe(false);
	});

	it("starts with the parts the job already has ticked", async () => {
		const job = contractorJobOf();
		job.parts[1].installed = 1;
		const { wrapper } = await opened(job, {}, {}, { tab: ["Parts"] });

		const ticks = wrapper.findAll("[data-part] input[type=checkbox]").map((tick) => tick.element.checked);
		expect(ticks).toEqual([false, true]);
	});

	it("shows only a badge for an installed part once the job is finished", async () => {
		const job = contractorJobOf({ status: "Completed", is_done: true, can_finish: false, details_hidden: true, other_parts_used: "Two screws" });
		job.parts[0].installed = 1;
		const { wrapper } = await opened(job, {}, {}, { tab: ["Parts"] });

		expect(wrapper.findAll("input[type=checkbox]")).toHaveLength(0);
		expect(wrapper.findAll("[data-part]")[0].text()).toContain("Installed");
		expect(wrapper.get("[data-other-parts]").text()).toContain("Two screws");
	});

	it("says so when there are no parts", async () => {
		const { wrapper } = await opened(contractorJobOf({ parts: [] }), {}, {}, { tab: ["Parts"] });

		expect(wrapper.find("[data-no-parts]").exists()).toBe(true);
	});
});

describe("finishing a job", () => {
	it("has no timer and keeps Finish job off until the form is complete", async () => {
		const { wrapper } = await openedFinish();
		expect(button(wrapper, "Start timer")).toBeUndefined();
		expect(button(wrapper, "Finish job").attributes("disabled")).toBeDefined();
		expect(wrapper.get("[data-problem]").text()).toBe("Choose how the job ended.");

		await fillFinish(wrapper);

		expect(button(wrapper, "Finish job").attributes("disabled")).toBeUndefined();
		expect(wrapper.find("[data-problem]").exists()).toBe(false);
	});

	it("asks for hours in quarter hours, and refuses a quarter-hour miss", async () => {
		const { wrapper } = await openedFinish();
		await fillFinish(wrapper, { hours: "1.3" });

		expect(button(wrapper, "Finish job").attributes("disabled")).toBeDefined();
		expect(wrapper.get("[data-problem]").text()).toContain("hours on site");
	});

	it("has no hours field, and does not ask for hours, when the company hides them", async () => {
		const { host, wrapper } = await openedFinish(contractorJobOf({ show_hours: false }), { finish_visit: contractorJobOf({ is_done: true, can_finish: false, status: "Completed" }) });
		expect(wrapper.find("[data-hours]").exists()).toBe(false);
		await fillFinish(wrapper, { hours: null });

		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		expect(host.call.mock.calls.at(-1)[1].hours).toBeUndefined();
	});

	it("sends how it ended, what was done, the hours, the ticked parts, the other parts, and the signature", async () => {
		const done = contractorJobOf({ status: "Completed", completion_status: "Fully Completed", is_done: true, can_finish: false, work_done: "Replaced the belt", hours: 1.5, signed: true, signed_by: "Jane Alvarez" });
		const { host, wrapper } = await openedFinish(undefined, { finish_visit: done });
		await tabButton(wrapper, "Parts").trigger("click");
		await wrapper.findAll("[data-part] input[type=checkbox]")[0].setValue(true);
		await tabButton(wrapper, "Finish").trigger("click");
		await fillFinish(wrapper);
		await wrapper.findAll("[data-finish] textarea")[1].setValue("Two screws");

		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		expect(host.call).toHaveBeenLastCalledWith("finish_visit", {
			task: "TASK-1",
			completion_status: "Fully Completed",
			work_done: "Replaced the belt",
			hours: 1.5,
			parts_installed: ["row-1"],
			other_parts_used: "Two screws",
			customer_not_present: 0,
			signed_by: "Jane Alvarez",
			signature: SIGNATURE,
		});
	});

	it("takes no name or signature from a customer who was not there, only the reason", async () => {
		const done = contractorJobOf({ status: "Completed", is_done: true, can_finish: false });
		const { host, wrapper } = await openedFinish(undefined, { finish_visit: done });
		await tabButton(wrapper, "Done").trigger("click");
		await wrapper.get("[data-finish] textarea").setValue("Replaced the belt");
		await wrapper.get("input[data-hours], [data-hours] input").setValue("2");
		await wrapper.get("[data-signature] input[type=checkbox]").setValue(true);
		await nextTick();
		expect(wrapper.findComponent(SignaturePad).exists()).toBe(false);
		expect(button(wrapper, "Finish job").attributes("disabled")).toBeDefined();

		await wrapper.get("[data-signature] textarea").setValue("Left the key with a neighbour");
		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		const args = host.call.mock.calls.at(-1)[1];
		expect(args).toMatchObject({ customer_not_present: 1, not_present_reason: "Left the key with a neighbour" });
		expect(args.signed_by).toBeUndefined();
		expect(args.signature).toBeUndefined();
	});

	it("shows the result, and no form, once the job is finished", async () => {
		const done = contractorJobOf({ status: "Completed", completion_status: "Fully Completed", is_done: true, can_finish: false, details_hidden: true, work_done: "Replaced the belt", hours: 1.5, signed: true, signed_by: "Jane Alvarez" });
		const { wrapper } = await openedFinish(undefined, { finish_visit: done });
		await fillFinish(wrapper);
		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		const result = wrapper.get("[data-result]");
		expect(result.text()).toContain("Fully Completed");
		expect(result.text()).toContain("Replaced the belt");
		expect(result.text()).toContain("1.5 h");
		expect(result.text()).toContain("Signed by Jane Alvarez");
		expect(wrapper.find("[data-finish]").exists()).toBe(false);
	});

	it("opens a finished job as read only, and a job whose customer was not there says why", async () => {
		const done = contractorJobOf({ status: "Completed", is_done: true, can_finish: false, work_done: "Ordered a part", customer_not_present: 1, not_present_reason: "Away" });
		const { wrapper } = await openedFinish(done);

		expect(wrapper.find("[data-finish]").exists()).toBe(false);
		expect(wrapper.get("[data-result]").text()).toContain("The customer was not there: Away");
	});

	it("keeps what was typed and says so when the job could not be finished", async () => {
		const { wrapper } = await openedFinish(undefined, {
			finish_visit: () => {
				throw new Error("offline");
			},
		});
		await fillFinish(wrapper);

		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		expect(wrapper.text()).toContain("The job was not finished. Check the form and the connection and try again.");
		expect(wrapper.get("[data-finish] textarea").element.value).toBe("Replaced the belt");
		expect(button(wrapper, "Finish job").attributes("disabled")).toBeUndefined();
	});
});

describe("a job the office reviews", () => {
	const sentResult = {
		completion_status: "Fully Completed",
		work_done: "Replaced the belt",
		hours: 1.5,
		other_parts_used: "Two screws",
		signed: true,
		signed_by: "Jane Alvarez",
	};

	it("says the result waits for the office, shows what was sent, and offers no form", async () => {
		const waiting = contractorJobOf({ ...sentResult, status: "Pending Review", awaiting_review: true, is_done: true, can_finish: false, details_hidden: true });
		const { wrapper } = await openedFinish(waiting);

		expect(wrapper.get("[data-awaiting-review]").text()).toContain("waiting for the office to review");
		expect(wrapper.get("[data-result]").text()).toContain("Replaced the belt");
		expect(wrapper.find("[data-finish]").exists()).toBe(false);
	});

	it("shows the badge of a waiting job as waiting for review", async () => {
		const waiting = contractorJobOf({ ...sentResult, status: "Pending Review", awaiting_review: true, is_done: true, can_finish: false, details_hidden: true });
		const { wrapper } = await opened(waiting);

		expect(wrapper.text()).toContain("Waiting for review");
	});

	it("says the office approved a Completed job", async () => {
		const approved = contractorJobOf({ ...sentResult, status: "Completed", is_done: true, can_finish: false, details_hidden: true });
		const { wrapper } = await openedFinish(approved);

		expect(wrapper.get("[data-approved]").text()).toContain("approved");
		expect(wrapper.find("[data-awaiting-review]").exists()).toBe(false);
	});

	it("shows the office's note on a job that was sent back, with the earlier result in the form to edit", async () => {
		const sentBack = contractorJobOf({ ...sentResult, status: "Working", review_note: "The belt photo is blurry." });
		const { wrapper } = await openedFinish(sentBack);

		expect(wrapper.get("[data-review-note]").text()).toContain("The belt photo is blurry.");
		expect(wrapper.get("[data-finish] textarea").element.value).toBe("Replaced the belt");
		expect(wrapper.get("[data-hours] input, input[data-hours]").element.value).toBe("1.5");
		expect(wrapper.get("[data-signature] input:not([type=checkbox])").element.value).toBe("Jane Alvarez");
	});

	it("finishes a job that was sent back again without the customer signing again", async () => {
		const sentBack = contractorJobOf({ ...sentResult, status: "Working", review_note: "The belt photo is blurry." });
		const waiting = contractorJobOf({ ...sentResult, status: "Pending Review", awaiting_review: true, is_done: true, can_finish: false });
		const { host, wrapper } = await openedFinish(sentBack, { finish_visit: waiting });
		await tabButton(wrapper, "Done").trigger("click");
		await wrapper.get("[data-finish] textarea").setValue("Replaced the belt and the roller");

		await button(wrapper, "Finish job").trigger("click");
		await flushPromises();

		const args = host.call.mock.calls.at(-1)[1];
		expect(args).toMatchObject({ task: "TASK-1", completion_status: "Fully Completed", work_done: "Replaced the belt and the roller", signed_by: "Jane Alvarez" });
		expect(args.signature).toBeUndefined();
		expect(wrapper.find("[data-awaiting-review]").exists()).toBe(true);
	});

});

describe("the photos of a job", () => {
	const photo = (name, own = true) => ({ name, file_name: `${name}.jpg`, own });
	const picked = (wrapper, file) => {
		const input = wrapper.get("[data-picker]");
		Object.defineProperty(input.element, "files", { value: [file], configurable: true });
		return input.trigger("change");
	};

	it("lists the photos with how many the job may have, and Delete only on the person's own", async () => {
		const { wrapper } = await openedFinish(contractorJobOf({ photos: [photo("FILE-1"), photo("FILE-2", false)] }));

		const rows = wrapper.findAll("[data-photo]");
		expect(rows.map((row) => row.text())).toEqual(["FILE-1.jpgDelete", "FILE-2.jpg"]);
		expect(wrapper.get("[data-photos]").text()).toContain("Photos (2 / 10)");
	});

	it("posts a picked picture to the job and lists the photos the server answers with", async () => {
		const file = new File(["bytes"], "belt.jpg", { type: "image/jpeg" });
		const upload = vi.fn(async () => ({ photos: [photo("FILE-1")] }));
		const { wrapper } = await openedFinish(undefined, {}, { upload });

		await picked(wrapper, file);
		await flushPromises();

		expect(upload).toHaveBeenCalledWith("upload_photo", file, { task: "TASK-1" });
		expect(wrapper.findAll("[data-photo]")).toHaveLength(1);
	});

	it("shows the reason the server gave when a photo is refused", async () => {
		const upload = vi.fn(async () => {
			throw new Error("A photo must be a JPEG, PNG or HEIC picture.");
		});
		const { wrapper } = await openedFinish(undefined, {}, { upload });

		await picked(wrapper, new File(["x"], "notes.pdf"));
		await flushPromises();

		expect(wrapper.get("[data-photos]").text()).toContain("A photo must be a JPEG, PNG or HEIC picture.");
	});

	it("deletes a photo on a tap on Delete", async () => {
		const { host, wrapper } = await openedFinish(contractorJobOf({ photos: [photo("FILE-1")] }), { delete_photo: { photos: [] } });

		await button(wrapper, "Delete").trigger("click");
		await flushPromises();

		expect(host.call).toHaveBeenCalledWith("delete_photo", { task: "TASK-1", file: "FILE-1" });
		expect(wrapper.findAll("[data-photo]")).toHaveLength(0);
	});

	it("takes no eleventh photo", async () => {
		const full = Array.from({ length: 10 }, (_, index) => photo(`FILE-${index}`));
		const { wrapper } = await openedFinish(contractorJobOf({ photos: full }));

		expect(button(wrapper, "Add photo").attributes("disabled")).toBeDefined();
	});

	it("accepts only the picture types the server takes", async () => {
		const { wrapper } = await openedFinish();

		expect(wrapper.get("[data-picker]").attributes("accept")).toContain("image/heic");
		expect(wrapper.get("[data-picker]").attributes("accept")).not.toContain("pdf");
	});
});
