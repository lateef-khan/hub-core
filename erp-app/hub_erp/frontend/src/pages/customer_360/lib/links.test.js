import { describe, expect, it } from "vitest";
import { chatLink, mailLink, telLink } from "./links.js";

describe("telLink", () => {
	it("keeps the digits and a leading plus", () => {
		expect(telLink("+1 512 555 0142")).toBe("tel:+15125550142");
		expect(telLink("(512) 555-0142")).toBe("tel:5125550142");
	});

	it("gives no link for a value with no digits", () => {
		expect(telLink("")).toBeNull();
		expect(telLink(null)).toBeNull();
		expect(telLink("n/a")).toBeNull();
	});
});

describe("mailLink", () => {
	it("links an address and nothing else", () => {
		expect(mailLink("jane.alvarez@example.com")).toBe("mailto:jane.alvarez@example.com");
		expect(mailLink("jane at example")).toBeNull();
		expect(mailLink("a b@example.com")).toBeNull();
		expect(mailLink(undefined)).toBeNull();
	});
});

describe("chatLink", () => {
	it("opens a web address", () => {
		expect(chatLink("https://chat.example.com/c/42")).toBe("https://chat.example.com/c/42");
		expect(chatLink("http://chat.example.com/c/42")).toBe("http://chat.example.com/c/42");
	});

	it("refuses an address that runs a script or is not an address", () => {
		expect(chatLink("javascript:alert(1)")).toBeNull();
		expect(chatLink("data:text/html,<script>alert(1)</script>")).toBeNull();
		expect(chatLink("not a link")).toBeNull();
		expect(chatLink(null)).toBeNull();
	});
});
