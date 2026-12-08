// License: MIT
// Scan anywhere (the pack flow, `shipping/scan.py` `open_by_scan`): a pick sheet's number scanned on any Desk screen
// opens that sheet. Loaded on every Desk page by `app_include_js` (hooks.py).
//
// A USB or Bluetooth scanner types like a keyboard: the text, then Enter, with a few milliseconds between keys. So a
// burst of keys that comes this fast and ends in Enter is a scan, and a person's typing and the keyboard shortcuts are not.
// Nothing is caught while a field has focus (the scan goes into the field as it always did) or a dialog is open. The server
// checks that the text is the exact name of an open pick sheet; anything else is refused with a short red message. The
// number of the sheet already on the screen opens nothing: a short message says it is already open.
//
// `hub_erp.scan_to_open.open(text)` is the same open, for the phone's camera button (`scan_camera_button.js`).
(() => {
	frappe.provide("hub_erp.scan_to_open");

	// A scanner's keys are well under this far apart; the quickest typist's are well over it.
	const MAX_GAP_MS = 40;
	// A sheet's number is longer than a short key sequence (`g` then `h`).
	const MIN_LENGTH = 4;

	hub_erp.scan_to_open.open = function (text) {
		// A dialog would need a click; a wrong scan shows a message that goes away.
		return hub_erp.data.read("hub:scan", "hub_erp.shipping.scan.open_by_scan", { text }, { silent: true }).then(
			(route) => (is_shown(route) ? already_open(route[2]) : frappe.set_route(...route)),
			(error) => frappe.show_alert({ message: refusal(error?.answer), indicator: "red" })
		);
	};

	// The sheet scanned is the one on the screen: opening it again would reload it, so the packer is only told, as
	// `part_scan.js` tells it when the sheet's own number is scanned into its Scan Part box.
	function already_open(name) {
		frappe.show_alert({ message: __("{0} is already open.", [name]), indicator: "blue" });
	}

	// Whether `route` (`["Form", doctype, name]`) is the form on the screen.
	function is_shown(route) {
		const shown = frappe.get_route?.() || [];
		return route.every((part, index) => shown[index] === part);
	}

	// The message `frappe.throw` sent, or the usual one when the answer has none (no connection, a server error).
	function refusal(r) {
		try {
			return JSON.parse(JSON.parse(r._server_messages)[0]).message;
		} catch {
			return __("No open pick sheet has this number.");
		}
	}

	function is_typing_target(target) {
		return Boolean(target?.isContentEditable) || ["INPUT", "TEXTAREA", "SELECT"].includes(target?.tagName);
	}

	let burst = "";
	let last_key_at = 0;

	document.addEventListener("keydown", (event) => {
		const fast = event.timeStamp - last_key_at <= MAX_GAP_MS;
		last_key_at = event.timeStamp;

		if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) {
			burst = "";
			return;
		}

		if (event.key === "Shift") return;

		if (event.key === "Enter") {
			const text = burst;
			burst = "";
			const caught =
				fast && text.length >= MIN_LENGTH && !is_typing_target(event.target) && !document.querySelector(".modal.show");
			if (caught) {
				// Enter would press a button that kept focus after a click.
				event.preventDefault();
				hub_erp.scan_to_open.open(text);
			}
			return;
		}

		if (event.key.length !== 1) {
			burst = "";
			return;
		}

		burst = fast ? burst + event.key : event.key;
	});
})();
