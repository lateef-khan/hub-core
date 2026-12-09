// License: MIT
// The saved views of the Traces page (docs/erp-app/traces-views.md, "Saved views"): this is the only code that knows where they
// live. Today that is the browser's storage, one key per site and user. The page calls only `list`, `load`, `save`,
// `remove`, `lastOpen` and `rememberOpen`, all async, so a store on the server can take this one's place with no other
// change.
//
// A view: `{ id, name, config, updated }`. `config` is what Perspective's `viewer.save()` gave: the table, the plugin, the
// columns, groups, filters, sorts and new columns. It is kept with each column by its key and given back with each column
// in words, in the user's language now (lib/columns.js). `lastOpen` may also name a starter view (lib/starter_views.js).
import { __ } from "../../../shared/i18n.js";
import { savedConfig, shownConfig } from "./columns.js";

// The views of version 1 were the Items card's, which the page no longer has: they are not read.
const VERSION = 2;

export function browserViews(storage, site, user) {
	const key = `hub_erp.traces.views.${site}.${user}`;
	const openKey = `hub_erp.traces.view.${site}.${user}`;

	// What is kept is outside data: an older version or a hand edit. An entry that is not a view is dropped, never thrown.
	const read = () => {
		try {
			const kept = JSON.parse(storage.getItem(key) || "null");
			return kept?.version === VERSION && Array.isArray(kept.views)
				? kept.views
						.map(checked)
						.filter(Boolean)
						.map((view) => ({ ...view, config: shownConfig(view.config) }))
				: [];
		} catch {
			return [];
		}
	};
	const write = (storageKey, value) => {
		try {
			if (value === null) storage.removeItem(storageKey);
			else storage.setItem(storageKey, value);
		} catch {
			throw new Error(__("This browser would not keep the view: its storage is full or turned off."));
		}
	};

	return {
		async list() {
			return read().sort((a, b) => a.name.localeCompare(b.name));
		},
		async load(id) {
			return read().find((view) => view.id === id) ?? null;
		},
		// Adds the view, or replaces the one with its id. Gives back the view as kept.
		async save(view) {
			const kept = checked({ ...view, id: view.id || newId(), updated: Date.now() });
			if (!kept) throw new Error(__("A view needs a name and what Perspective shows."));

			const views = [...read().filter((other) => other.id !== kept.id), kept];
			write(key, JSON.stringify({ version: VERSION, views: views.map((view) => ({ ...view, config: savedConfig(view.config) })) }));
			return kept;
		},
		async remove(id) {
			const views = read().filter((view) => view.id !== id);
			write(key, JSON.stringify({ version: VERSION, views: views.map((view) => ({ ...view, config: savedConfig(view.config) })) }));
		},
		// The view the page had open when it was left, so it opens it again.
		async lastOpen() {
			return storage.getItem(openKey) || null;
		},
		async rememberOpen(id) {
			write(openKey, id || null);
		},
	};
}

// Perspective checks the config itself when the view is opened, and says what is wrong with it: here it only has to be a
// config of a table.
function checked(view) {
	const isText = (value) => typeof value === "string" && value.trim().length > 0;
	const config = view?.config;
	if (!view || !isText(view.id) || !isText(view.name) || !config || typeof config !== "object" || Array.isArray(config) || !config.table) return null;

	return { id: view.id, name: view.name.trim(), config, updated: Number.isFinite(view.updated) ? view.updated : 0 };
}

// randomUUID needs a secure context (https or localhost); getRandomValues works on plain http too.
function newId() {
	const { crypto } = globalThis;
	if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
