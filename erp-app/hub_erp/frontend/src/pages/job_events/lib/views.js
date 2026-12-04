// License: MIT
// The saved views of the Job Events page's Items card (docs/erp-app/job-events-items.md, "Views"): this is the only code that
// knows where they live. Today that is the browser's storage, one key per site and user. The page calls only `list`, `load`,
// `save`, `remove`, `lastOpen` and `rememberOpen`, all async, so a store on the server can take this one's place with no
// other change.
//
// A view: `{ id, name, operation, item, field, values: [{ value, label, color }], updated }`. `operation` is the root span's
// `code.function.name` (a job's method). `item` is the item name the field is read on (null: every item of the operation). `values` keeps the labels and colors the user gave, in the order the chart shows them.
import { __ } from "../../../shared/i18n.js";

const VERSION = 1;

export function browserViews(storage, site, user) {
	const key = `hub_erp.job_events.views.${site}.${user}`;
	const openKey = `hub_erp.job_events.view.${site}.${user}`;

	// What is kept is outside data: an older version or a hand edit. An entry that is not a view is dropped, never thrown.
	const read = () => {
		try {
			const kept = JSON.parse(storage.getItem(key) || "null");
			return kept?.version === VERSION && Array.isArray(kept.views) ? kept.views.map(checked).filter(Boolean) : [];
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
			if (!kept) throw new Error(__("A view needs a name, an operation and a field."));

			write(key, JSON.stringify({ version: VERSION, views: [...read().filter((other) => other.id !== kept.id), kept] }));
			return kept;
		},
		async remove(id) {
			write(key, JSON.stringify({ version: VERSION, views: read().filter((view) => view.id !== id) }));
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

function checked(view) {
	const isText = (value) => typeof value === "string" && value.length > 0;
	if (!view || !isText(view.id) || !isText(view.name) || !isText(view.operation) || !isText(view.field)) return null;

	const values = (Array.isArray(view.values) ? view.values : [])
		.filter((entry) => isText(entry?.value))
		.map((entry) => ({
			value: entry.value,
			label: typeof entry.label === "string" ? entry.label : "",
			color: isText(entry.color) ? entry.color : null,
		}));
	return {
		id: view.id,
		name: view.name.trim(),
		operation: view.operation,
		item: isText(view.item) ? view.item : null,
		field: view.field,
		values,
		updated: Number.isFinite(view.updated) ? view.updated : 0,
	};
}

// randomUUID needs a secure context (https or localhost); getRandomValues works on plain http too.
function newId() {
	const { crypto } = globalThis;
	if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
