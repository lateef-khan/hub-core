// The chat of the Ask AI side panel, mounted as the Desk script mounts it (`hub_erp.ask_ai.mount(host)`): CopilotKit's chat in the
// host's shadow root, with no backend.
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "./main.js";

let host;
let chat;

beforeEach(() => {
	vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("no network in the Ask AI panel"))));
	vi.spyOn(XMLHttpRequest.prototype, "open");
	vi.spyOn(console, "warn");
	host = document.createElement("div");
	document.body.append(host);
});

afterEach(() => {
	chat?.destroy();
	host.remove();
	document.documentElement.removeAttribute("data-theme");
	vi.restoreAllMocks();
	vi.unstubAllGlobals();
});

async function open() {
	chat = window.hub_erp.ask_ai.mount(host);
	await flushPromises();
	return host.shadowRoot;
}

async function send(root, text) {
	const box = root.querySelector("textarea");
	box.value = text;
	box.dispatchEvent(new Event("input"));
	await flushPromises();
	box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
	await flushPromises();
	await new Promise((resolve) => setTimeout(resolve, 50));
	await flushPromises();
}

describe("the Ask AI chat", () => {
	it("says it is not connected yet before anything is typed", async () => {
		const root = await open();

		expect(root.textContent).toContain("Not connected yet");
	});

	it("answers a message in the browser that it is not connected, and calls no server", async () => {
		const root = await open();

		await send(root, "Which orders are late?");

		expect(root.textContent).toContain("Which orders are late?");
		expect(root.textContent).toContain("Nothing was sent");
		expect(fetch).not.toHaveBeenCalled();
		expect(XMLHttpRequest.prototype.open).not.toHaveBeenCalled();
	});

	it("shows no CopilotKit license warning", async () => {
		const root = await open();

		await send(root, "hello");

		expect(root.querySelector("[data-testid=copilot-license-banner]")).toBeNull();
		expect(root.textContent).not.toMatch(/licen[cs]e/i);
		expect(console.warn.mock.calls.flat().join(" ")).not.toMatch(/licen[cs]e/i);
	});

	it("follows the Desk's dark theme", async () => {
		const root = await open();
		const surface = root.querySelector(".hub-ask-ai-chat");

		document.documentElement.setAttribute("data-theme", "dark");
		await flushPromises();
		expect(surface.classList.contains("dark")).toBe(true);

		document.documentElement.setAttribute("data-theme", "light");
		await flushPromises();
		expect(surface.classList.contains("dark")).toBe(false);
	});
});
