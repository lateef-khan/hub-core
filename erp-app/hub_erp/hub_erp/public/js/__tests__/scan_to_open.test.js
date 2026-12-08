import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The listener on `document`, as a scanner drives it: its keys come a few milliseconds apart, a person's 100 ms or more.
const SCANNER_GAP = 10;
const PERSON_GAP = 150;

function load() {
	const listeners = {};
	const document = {
		addEventListener: (type, listener) => (listeners[type] = listener),
		querySelector: vi.fn(() => null),
	};
	// Each call waits until the test answers it (`answers[n].resolve` or `.reject`).
	const answers = [];
	const server = vi.fn(() => new Promise((resolve, reject) => answers.push({ resolve, reject })));
	const show_alert = vi.fn();
	const set_route = vi.fn();
	const get_route = vi.fn(() => ["List", "Sales Order", "List"]);
	const { hub_erp } = runDeskScript(["scan_to_open.js"], {
		globals: { document, __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]) },
		server,
		frappe: { show_alert, set_route, get_route },
	});
	return { document, server, answers, data: hub_erp.data, show_alert, set_route, get_route, keydown: listeners.keydown };
}

// Types `text` and Enter into `target`, `gap` milliseconds apart. Returns the Enter key event.
function type(keydown, text, { gap = SCANNER_GAP, target = { tagName: "BODY" }, modifiers = {}, repeat = false } = {}) {
	let time = 1000;
	for (const key of text) {
		time += gap;
		keydown({ key, target, timeStamp: time, preventDefault: vi.fn(), repeat, ...modifiers });
	}
	time += gap;
	const enter = { key: "Enter", target, timeStamp: time, preventDefault: vi.fn(), ...modifiers };
	keydown(enter);
	return enter;
}

const opened = (server) => server.mock.calls.map(([, args]) => args);
const flush = () => new Promise((resolve) => setTimeout(resolve));

describe("a scanner's burst of keys and Enter, when nothing has focus", () => {
	it("asks the server to open the sheet with that number, and Enter does nothing else", () => {
		const { server, keydown } = load();
		const enter = type(keydown, "SHIP-2026-00017");
		expect(opened(server)).toEqual([{ text: "SHIP-2026-00017" }]);
		expect(server.mock.calls[0][0]).toBe("hub_erp.shipping.scan.open_by_scan");
		expect(enter.preventDefault).toHaveBeenCalled();
	});

	it("opens the route the server answers", async () => {
		const { answers, set_route, keydown } = load();
		type(keydown, "SHIP-2");
		answers[0].resolve(["Form", "Delivery Note", "SHIP-2"]);
		await flush();
		expect(set_route).toHaveBeenCalledWith("Form", "Delivery Note", "SHIP-2");
	});

	it("does not open the sheet already on the screen again, and says it is open", async () => {
		const { answers, set_route, get_route, show_alert, keydown } = load();
		get_route.mockReturnValue(["Form", "Delivery Note", "SHIP-2"]);
		type(keydown, "SHIP-2");
		answers[0].resolve(["Form", "Delivery Note", "SHIP-2"]);
		await flush();
		expect(set_route).not.toHaveBeenCalled();
		expect(show_alert).toHaveBeenCalledWith({ message: "SHIP-2 is already open.", indicator: "blue" });
	});

	it("opens another sheet from a sheet's form", async () => {
		const { answers, set_route, get_route, keydown } = load();
		get_route.mockReturnValue(["Form", "Delivery Note", "SHIP-1"]);
		type(keydown, "SHIP-2");
		answers[0].resolve(["Form", "Delivery Note", "SHIP-2"]);
		await flush();
		expect(set_route).toHaveBeenCalledWith("Form", "Delivery Note", "SHIP-2");
	});

	it("shows the server's refusal as a red alert, not a dialog to close", async () => {
		const { answers, data, show_alert, keydown } = load();
		type(keydown, "NOPE-1");
		const refusal = JSON.stringify([JSON.stringify({ message: "No open pick sheet has this number." })]);
		answers[0].reject({ answer: { _server_messages: refusal } });
		await flush();
		expect(show_alert).toHaveBeenCalledWith({ message: "No open pick sheet has this number.", indicator: "red" });
		expect(data.read.mock.calls[0][3]).toEqual({ silent: true });
	});

	it("takes the next burst after a burst", () => {
		const { server, keydown } = load();
		type(keydown, "SHIP-1");
		type(keydown, "SHIP-2");
		expect(opened(server)).toEqual([{ text: "SHIP-1" }, { text: "SHIP-2" }]);
	});
});

describe("keys that are not a scanner", () => {
	it.each([
		["a person typing", "SHIP-2", { gap: PERSON_GAP }],
		["a key held down", "aaaaaa", { repeat: true }],
		["a short key sequence", "g h", {}],
		["keys with Ctrl held", "SHIP-2", { modifiers: { ctrlKey: true } }],
		["keys with Alt held", "SHIP-2", { modifiers: { altKey: true } }],
		["a burst typed into an input", "SHIP-2", { target: { tagName: "INPUT" } }],
		["a burst typed into a text area", "SHIP-2", { target: { tagName: "TEXTAREA" } }],
		["a burst typed into a select", "SHIP-2", { target: { tagName: "SELECT" } }],
		["a burst typed into an editable block", "SHIP-2", { target: { tagName: "DIV", isContentEditable: true } }],
	])("are not caught: %s", (_case, text, options) => {
		const { server, keydown } = load();
		const enter = type(keydown, text, options);
		expect(server).not.toHaveBeenCalled();
		expect(enter.preventDefault).not.toHaveBeenCalled();
	});

	it("are not caught while a dialog is open", () => {
		const { document, server, keydown } = load();
		document.querySelector.mockReturnValue({});
		type(keydown, "SHIP-2");
		expect(server).not.toHaveBeenCalled();
		expect(document.querySelector).toHaveBeenCalledWith(".modal.show");
	});

	it("are not caught when Enter comes long after the burst", () => {
		const { server, keydown } = load();
		keydown({ key: "S", target: { tagName: "BODY" }, timeStamp: 1000, preventDefault: vi.fn() });
		keydown({ key: "H", target: { tagName: "BODY" }, timeStamp: 1010, preventDefault: vi.fn() });
		keydown({ key: "I", target: { tagName: "BODY" }, timeStamp: 1020, preventDefault: vi.fn() });
		keydown({ key: "P", target: { tagName: "BODY" }, timeStamp: 1030, preventDefault: vi.fn() });
		keydown({ key: "Enter", target: { tagName: "BODY" }, timeStamp: 3000, preventDefault: vi.fn() });
		expect(server).not.toHaveBeenCalled();
	});
});
