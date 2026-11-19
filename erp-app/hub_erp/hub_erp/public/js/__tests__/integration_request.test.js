import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// Retry on an Integration Request (integration_request/retry.py): the server says in `__onload.retry` whether the request
// failed and its service has a retry.
function open_request(onload) {
	const button = { addClass: vi.fn() };
	const frappe = { confirm: vi.fn((_question, yes) => yes()) };
	const server = vi.fn(() => Promise.resolve("MAT-DN-00001"));
	const { form_handlers } = runDeskScript("integration_request.js", { frappe, server });
	const frm = {
		doc: { name: "IR-1", request_id: "MAT-DN-00001", __onload: onload },
		add_custom_button: vi.fn(() => button),
		reload_doc: vi.fn(() => Promise.resolve()),
	};
	form_handlers["Integration Request"].refresh(frm);
	return { frm, server };
}

describe("the Retry button of an Integration Request", () => {
	it("retries the request on the server and reloads it", async () => {
		const { frm, server } = open_request({ retry: true });
		const [label, click] = frm.add_custom_button.mock.calls[0];
		expect(label).toBe("Retry");
		await click();
		expect(server).toHaveBeenCalledWith("hub_erp.integration_request.retry.retry", { name: "IR-1" });
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it.each([
		["a request the server gives no retry", { retry: false }],
		["a request with no onload", undefined],
	])("is not on %s", (_name, onload) => {
		expect(open_request(onload).frm.add_custom_button).not.toHaveBeenCalled();
	});
});
