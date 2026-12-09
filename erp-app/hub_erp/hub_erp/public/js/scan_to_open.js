(() => {
	frappe.provide("hub_erp.scan_to_open");

	const MAX_GAP_MS = 40;
	const MIN_LENGTH = 4;

	hub_erp.scan_to_open.open = function (text) {
		return hub_erp.data.read("hub:scan", "hub_erp.shipping.scan.open_by_scan", { text }, { silent: true }).then(
			(route) => (is_shown(route) ? already_open(route[2]) : frappe.set_route(...route)),
			(error) => frappe.show_alert({ message: refusal(error?.answer), indicator: "red" })
		);
	};

	function already_open(name) {
		frappe.show_alert({ message: __("{0} is already open.", [name]), indicator: "blue" });
	}

	function is_shown(route) {
		const shown = frappe.get_route?.() || [];
		return route.every((part, index) => shown[index] === part);
	}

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
