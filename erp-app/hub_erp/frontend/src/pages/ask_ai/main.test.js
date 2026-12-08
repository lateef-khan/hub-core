// The chat of the Ask AI side panel, mounted as the Desk script mounts it (`hub_erp.ask_ai.mount(host)`): CopilotKit's chat in the
// host's shadow root. On a site that is not connected it answers in the browser; on a connected one it streams the answer of the
// ERP's Ask AI route (hub_erp/ask_ai/api.py), a fake here.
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
	delete window.frappe;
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

// The AG-UI events the route streams back. The run id is the server's, not the one the browser sent.
function agnoAnswer(text) {
	const events = [
		{ type: "RUN_STARTED", threadId: "t", runId: "server-run" },
		{ type: "TEXT_MESSAGE_START", messageId: "answer-1", role: "assistant" },
		{ type: "TEXT_MESSAGE_CONTENT", messageId: "answer-1", delta: text },
		{ type: "TEXT_MESSAGE_END", messageId: "answer-1" },
		{ type: "RUN_FINISHED", threadId: "t", runId: "server-run" },
	];
	const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");

	return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

describe("the Ask AI chat on a connected site", () => {
	beforeEach(() => {
		window.frappe = { boot: { hub_ask_ai_connected: true }, csrf_token: "csrf-1" };
		fetch.mockImplementation(() => Promise.resolve(agnoAnswer("Two orders are late.")));
	});

	it("asks the site's Ask AI route, signed in as the Desk user, and shows the streamed answer", async () => {
		const root = await open();

		await send(root, "Which orders are late?");

		const [url, request] = fetch.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.ask_ai.api.run");
		expect(request.method).toBe("POST");
		expect(request.headers["X-Frappe-CSRF-Token"]).toBe("csrf-1");
		expect(JSON.parse(request.body).messages.at(-1).content).toBe("Which orders are late?");
		expect(root.textContent).toContain("Two orders are late.");
		expect(root.textContent).not.toContain("Not connected yet");
	});

	it("shows the route's own message when the route refuses the question", async () => {
		// The framework's error answer: `_server_messages` is a JSON list of JSON messages.
		const refusal = {
			exc_type: "ServiceUnavailableError",
			_server_messages: JSON.stringify([JSON.stringify({ message: "Ask AI could not reach the assistant." })]),
		};
		fetch.mockImplementation(() =>
			Promise.resolve(new Response(JSON.stringify(refusal), { status: 503, headers: { "Content-Type": "application/json" } })),
		);
		vi.spyOn(console, "error").mockImplementation(() => {});
		const root = await open();

		await send(root, "Which orders are late?");

		expect(root.textContent).toContain("Ask AI could not reach the assistant.");
	});

	it("shows why an answer stopped", async () => {
		const events = [
			{ type: "RUN_STARTED", threadId: "t", runId: "server-run" },
			{ type: "TEXT_MESSAGE_START", messageId: "answer-1", role: "assistant" },
			{ type: "TEXT_MESSAGE_CONTENT", messageId: "answer-1", delta: "Two orders" },
			{ type: "RUN_ERROR", message: "The answer stopped: the assistant did not answer in time." },
		];
		const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");
		fetch.mockImplementation(() => Promise.resolve(new Response(body, { headers: { "Content-Type": "text/event-stream" } })));
		const root = await open();

		await send(root, "Which orders are late?");

		expect(root.textContent).toContain("Two orders");
		expect(root.textContent).toContain("The answer stopped: the assistant did not answer in time.");
	});
});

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
