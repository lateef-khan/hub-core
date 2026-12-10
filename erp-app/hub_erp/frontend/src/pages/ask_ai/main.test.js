import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import "./main.js";

const HELPER = { name: "helper", title: "Helper" };
const BUYER = { name: "buyer", title: "Buyer" };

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

async function open({ agents = [HELPER], connected = false, full = false, page } = {}) {
	chat = window.hub_erp.ask_ai.mount(host, { agents, connected, full, page });
	await flushPromises();
	return host.shadowRoot;
}

async function settle() {
	await flushPromises();
	await new Promise((resolve) => setTimeout(resolve, 50));
	await flushPromises();
}

async function send(root, text) {
	const box = root.querySelector("textarea");
	box.value = text;
	box.dispatchEvent(new Event("input"));
	await flushPromises();
	box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
	await settle();
}

function answered(body) {
	return Promise.resolve(new Response(JSON.stringify({ message: body }), { status: 200, headers: { "Content-Type": "application/json" } }));
}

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
		window.frappe = { csrf_token: "csrf-1" };
		fetch.mockImplementation(() => Promise.resolve(agnoAnswer("Two orders are late.")));
	});

	it("asks the site's Ask AI route for the agent, signed in as the person, and shows the streamed answer", async () => {
		const root = await open({ connected: true });

		await send(root, "Which orders are late?");

		const [url, request] = fetch.mock.calls[0];
		expect(url).toBe("/api/method/hub_erp.ask_ai.api.run?agent=helper");
		expect(request.method).toBe("POST");
		expect(request.headers["X-Frappe-CSRF-Token"]).toBe("csrf-1");
		expect(JSON.parse(request.body).messages.at(-1).content).toBe("Which orders are late?");
		expect(root.textContent).toContain("Two orders are late.");
		expect(root.textContent).not.toContain("Not connected yet");
	});

	it("shows the route's own message when the route refuses the question", async () => {
		const refusal = {
			exc_type: "ServiceUnavailableError",
			_server_messages: JSON.stringify([JSON.stringify({ message: "Ask AI could not reach the assistant." })]),
		};
		fetch.mockImplementation(() =>
			Promise.resolve(new Response(JSON.stringify(refusal), { status: 503, headers: { "Content-Type": "application/json" } })),
		);
		vi.spyOn(console, "error").mockImplementation(() => {});
		const root = await open({ connected: true });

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
		const root = await open({ connected: true });

		await send(root, "Which orders are late?");

		expect(root.textContent).toContain("Two orders");
		expect(root.textContent).toContain("The answer stopped: the assistant did not answer in time.");
	});
});

describe("the page the person has open", () => {
	const PAGE = "The ERP page the person has open";

	beforeEach(() => {
		window.frappe = { csrf_token: "csrf-1" };
		fetch.mockImplementation(() => Promise.resolve(agnoAnswer("Two orders are late.")));
	});

	const sentContext = (call = 0) => JSON.parse(fetch.mock.calls[call][1].body).context;

	it("goes with the run as AG-UI's context: the record's DocType and name", async () => {
		const root = await open({ connected: true, page: "Sales Order SO-0123" });

		await send(root, "Is this late?");

		expect(sentContext()).toEqual([{ description: PAGE, value: "Sales Order SO-0123" }]);
	});

	it("follows the person to the next page, for the next run", async () => {
		const root = await open({ connected: true, page: "Sales Order SO-0123" });
		await send(root, "Is this late?");

		chat.setPage("Customer CUST-0001");
		await settle();
		await send(root, "And this one?");

		expect(sentContext(0)).toEqual([{ description: PAGE, value: "Sales Order SO-0123" }]);
		expect(sentContext(1)).toEqual([{ description: PAGE, value: "Customer CUST-0001" }]);
	});

	it("is not sent once the person leaves for a page that has none", async () => {
		const root = await open({ connected: true, page: "Sales Order SO-0123" });

		chat.setPage("");
		await settle();
		await send(root, "What can you do?");

		expect(sentContext()).toEqual([]);
	});

	it("starts with none when the chat opens on a page that has none, and takes the next page", async () => {
		const root = await open({ connected: true });

		chat.setPage("new Sales Order");
		await settle();
		await send(root, "Help me fill this in.");

		expect(sentContext()).toEqual([{ description: PAGE, value: "new Sales Order" }]);
	});
});

describe("the agent picker", () => {
	beforeEach(() => {
		window.frappe = { csrf_token: "csrf-1" };
		fetch.mockImplementation(() => Promise.resolve(agnoAnswer("Two orders are late.")));
	});

	it("offers a person with two agents both, and sends the question to the one they pick", async () => {
		const root = await open({ agents: [HELPER, BUYER], connected: true });
		const picker = root.querySelector(".hub-ask-ai-agent-picker select");

		const titles = [...picker.options].map((option) => option.textContent);
		picker.value = "buyer";
		picker.dispatchEvent(new Event("change"));
		await settle();
		await send(root, "Which orders are late?");

		expect(titles).toEqual(["Helper", "Buyer"]);
		expect(fetch.mock.calls[0][0]).toBe("/api/method/hub_erp.ask_ai.api.run?agent=buyer");
	});
});

describe("the old chats on the full page", () => {
	const OLD = [
		{ id: "thread-old", title: "Which orders are late?", updated: "2026-12-08T10:00:00Z" },
		{ id: "thread-older", title: "Who is our biggest customer?", updated: "2026-12-07T10:00:00Z" },
	];
	const OLD_MESSAGES = [
		{ id: "m-1", role: "user", content: "Which orders are late?" },
		{ id: "m-2", role: "assistant", content: "Order 1001 is late." },
	];

	beforeEach(() => {
		window.frappe = { csrf_token: "csrf-1" };
		fetch.mockImplementation((url) => {
			if (url.startsWith("/api/method/hub_erp.ask_ai.api.chats?")) return answered(OLD);
			if (url.startsWith("/api/method/hub_erp.ask_ai.api.chat?")) return answered(OLD_MESSAGES);
			return Promise.resolve(agnoAnswer("Two orders are late."));
		});
	});

	const listed = (root) => [...root.querySelectorAll(".hub-ask-ai-old-chats li button")];

	it("lists the person's old chats with the agent", async () => {
		const root = await open({ connected: true, full: true });

		expect(listed(root).map((button) => button.textContent.trim())).toEqual([
			"Which orders are late?",
			"Who is our biggest customer?",
		]);
		expect(fetch.mock.calls[0][0]).toBe("/api/method/hub_erp.ask_ai.api.chats?agent=helper");
	});

	it("opens an old chat with its questions and answers", async () => {
		const root = await open({ connected: true, full: true });

		listed(root)[0].click();
		await settle();

		expect(fetch.mock.calls.map(([url]) => url)).toContain("/api/method/hub_erp.ask_ai.api.chat?agent=helper&thread=thread-old");
		expect(root.textContent).toContain("Order 1001 is late.");
		expect(listed(root)[0].getAttribute("aria-current")).toBe("true");
	});

	it("starts a new chat from an old one and reads the list again", async () => {
		const root = await open({ connected: true, full: true });
		listed(root)[0].click();
		await settle();

		root.querySelector(".hub-ask-ai-new-chat").click();
		await settle();

		expect(root.textContent).toContain("Ask the assistant");
		expect(fetch.mock.calls.filter(([url]) => url.includes(".chats?"))).toHaveLength(2);
	});

	it("shows the old chats once the side panel becomes the full page", async () => {
		const root = await open({ connected: true, full: false });

		chat.setFull(true);
		await settle();

		expect(listed(root)).toHaveLength(2);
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
