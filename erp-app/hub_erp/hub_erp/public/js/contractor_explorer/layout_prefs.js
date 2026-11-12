// License: MIT
// What the office chose for the Contractor Explorer page, kept in this browser: whether the map beside the list is hidden, and
// which columns it hid. A missing, unreadable or odd value is the default (the map shown, every column), so a bad value in
// storage never breaks the page.
const KEY = "hub_erp.contractor_explorer.layout";

export function loadPrefs(storage = window.localStorage) {
	try {
		const saved = JSON.parse(storage.getItem(KEY));
		return {
			mapHidden: saved?.mapHidden === true,
			hiddenColumns: Array.isArray(saved?.hiddenColumns) ? saved.hiddenColumns.filter((id) => typeof id === "string") : [],
		};
	} catch {
		return { mapHidden: false, hiddenColumns: [] };
	}
}

export function savePrefs(prefs, storage = window.localStorage) {
	try {
		storage.setItem(KEY, JSON.stringify(prefs));
	} catch {
		// Storage is full or blocked: the choice lasts until the page closes.
	}
}
