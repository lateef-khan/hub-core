// License: MIT
// The one search box of the Desk and the shop (docs/erp-app/search/who-asks.md). `hub_erp.search.box` ties a text box to a search: it waits for a
// pause in typing, asks only when the text is long enough, sends at once on Enter, and shows only the answer to the newest text, so a
// slow answer to an old text never replaces a newer one. The fewest characters of a DocType are its search rule's, in the boot
// (`hub_erp_search`, search/boot.py).
frappe.provide("hub_erp.search");

// The pause after the last key before the box asks.
hub_erp.search.WAIT_MS = 300;

// The fewest characters a search of `doctype` asks with: its rule's, or `fallback` when the boot has none for it.
hub_erp.search.min_chars = function (doctype, fallback = 1) {
	const known = frappe.boot?.hub_erp_search?.min_chars || {};
	return known[doctype] ?? fallback;
};

// A counter of calls: `next()` starts one and gives its ticket; `is_newest(ticket)` says no call started since.
hub_erp.search.newest = function () {
	let last = 0;
	return { next: () => ++last, is_newest: (ticket) => ticket === last };
};

// Ties a text box to a search. `ask(text)` gives a promise of the answer; `show(answer, text)` draws it. Text shorter than
// `min_chars` asks nothing and shows `show(null, text)` at once. An answer that fails shows nothing: the framework's call has told the person.
// With `input` (a jQuery object or an element) the box listens to its keys: it asks `wait` ms after the last one, and at once on Enter.
// A box whose own control already waits for a pause (a framework Data control's `onchange`) gives no `input` and calls `run()` itself;
// `text()` then reads what is typed. Returns `{ run, cancel }`: `run()` asks now, `cancel()` drops what is waiting and any answer
// still to come.
hub_erp.search.box = function ({ input, text, ask, show, min_chars = 1, wait = hub_erp.search.WAIT_MS }) {
	const calls = hub_erp.search.newest();
	const listen = (event, handler) => (input.on ? input.on(event, handler) : input.addEventListener(event, handler));
	const read = () => {
		if (text) return text();
		return input.val ? input.val() : input.value;
	};
	const typed = () => String(read() || "").trim();
	let timer = null;

	const run = () => {
		clearTimeout(timer);
		timer = null;
		const now = typed();
		const ticket = calls.next();
		if (now.length < min_chars) return show(null, now);

		return Promise.resolve(ask(now)).then(
			(answer) => calls.is_newest(ticket) && show(answer, now),
			() => {}
		);
	};
	const cancel = () => {
		clearTimeout(timer);
		timer = null;
		calls.next();
	};

	if (input) {
		listen("input", () => {
			clearTimeout(timer);
			timer = setTimeout(run, wait);
		});
		listen("keydown", (event) => {
			if (event.key === "Enter") run();
		});
	}

	return { run, cancel };
};
