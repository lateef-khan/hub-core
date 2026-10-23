import { describe, expect, it } from "vitest";
import { extensionOf, moreCount } from "../attachments.js";

describe("moreCount", () => {
	it("counts the files the server did not send", () => {
		expect(moreCount({ attachment_count: 5, attachments: [{}, {}, {}] })).toBe(2);
	});

	it("is zero when every file is shown, or the row has none", () => {
		expect(moreCount({ attachment_count: 2, attachments: [{}, {}] })).toBe(0);
		expect(moreCount({})).toBe(0);
		expect(moreCount({ attachment_count: 0, attachments: [] })).toBe(0);
	});
});

describe("extensionOf", () => {
	it("is the extension in capitals", () => {
		expect(extensionOf("drawing.pdf")).toBe("PDF");
		expect(extensionOf("parts.list.xlsx")).toBe("XLSX");
	});

	it("is cut to four letters and is FILE when the name has none", () => {
		expect(extensionOf("model.stepfile")).toBe("STEP");
		expect(extensionOf("README")).toBe("FILE");
		expect(extensionOf("")).toBe("FILE");
	});
});
