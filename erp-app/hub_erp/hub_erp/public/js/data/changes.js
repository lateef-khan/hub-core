// License: MIT
// Clears kept answers when the framework says a DocType changed. After the commit of each save, insert and delete, the framework's
// `Document.notify_update` sends `list_update` ({doctype, name, user}) to the DocType's room; a page joins the room with
// `frappe.realtime.doctype_subscribe`, as the framework's own report view and kanban do. The first kept answer about a DocType (key
// rule: keys.js) joins its room; a `list_update` for it marks its answers old, and those on screen are read again.
//
// The framework sends nothing for `frappe.db.set_value`, raw SQL, an import, a patch or a migrate, nor when the socket is down: the
// short keep time of the store (store.js) is the backstop. The page never leaves a room: the framework's own list of the same
// DocType may still need it, and a message for a DocType with nothing kept clears nothing.
import { doctypeOf } from "./keys.js";

// Saves often come in a burst (a submit saves its lines too): one clear for the burst.
export const CHANGE_WAIT_MS = 1000;

// `realtime()` gives the framework's realtime client, or nothing (a website page, a test): then no room is joined. Returns `stop`.
export function watchChanges(client, realtime) {
	const joined = new Set();
	const timers = new Map();
	let socket = null;

	const onChange = (data) => {
		const doctype = data?.doctype;
		if (!joined.has(doctype) || timers.has(doctype)) return;

		timers.set(
			doctype,
			setTimeout(() => {
				timers.delete(doctype);
				client.invalidateQueries({ queryKey: [doctype] });
			}, CHANGE_WAIT_MS)
		);
	};

	const onEvent = (event, data) => {
		if (event === "list_update") onChange(data);
	};

	const join = (doctype) => {
		const live = realtime();
		// Before Desk starts its socket there is nothing to listen on: the room is joined with the next answer kept.
		if (!live?.socket || joined.has(doctype)) return;

		// `onAny`, not `on`: the framework's list view calls `off("list_update")` with no handler, which drops every `on` listener.
		if (!socket) {
			socket = live.socket;
			socket.onAny(onEvent);
		}

		live.doctype_subscribe(doctype);
		joined.add(doctype);
	};

	const unsubscribe = client.getQueryCache().subscribe((event) => {
		if (event.type !== "added") return;

		const doctype = doctypeOf(event.query.queryKey);
		if (doctype) join(doctype);
	});

	return () => {
		unsubscribe();
		timers.forEach((timer) => clearTimeout(timer));
		timers.clear();
		socket?.offAny(onEvent);
	};
}
