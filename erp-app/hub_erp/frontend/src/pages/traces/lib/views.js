// License: MIT
import { __ } from "../../../shared/i18n.js";
import { savedConfig, shownConfig } from "./columns.js";

const VERSION = 2;

export function browserViews(storage, site, user) {
	const key = `hub_erp.traces.views.${site}.${user}`;
	const openKey = `hub_erp.traces.view.${site}.${user}`;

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
		async lastOpen() {
			return storage.getItem(openKey) || null;
		},
		async rememberOpen(id) {
			write(openKey, id || null);
		},
	};
}

function checked(view) {
	const isText = (value) => typeof value === "string" && value.trim().length > 0;
	const config = view?.config;
	if (!view || !isText(view.id) || !isText(view.name) || !config || typeof config !== "object" || Array.isArray(config) || !config.table) return null;

	return { id: view.id, name: view.name.trim(), config, updated: Number.isFinite(view.updated) ? view.updated : 0 };
}

function newId() {
	const { crypto } = globalThis;
	if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
