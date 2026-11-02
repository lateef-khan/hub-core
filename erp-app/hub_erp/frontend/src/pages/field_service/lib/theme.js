// License: MIT
// The page follows the staff screen's theme (Desk's own): the user's "Desk Theme" setting, Light, Dark or Automatic, which
// Frappe keeps on the User. frappe-ui's colors are CSS variables that change with `<html data-theme>`, so this sets that
// attribute, and Desk's own `data-theme-mode`. Automatic follows the device and keeps following it.
import { ref } from "vue";

export const THEMES = ["Light", "Dark", "Automatic"];

// The setting the page shows now. The menu reads it to mark the chosen theme.
export const themeSetting = ref("Light");

const DARK_QUERY = "(prefers-color-scheme: dark)";

// "light" or "dark" for what the setting says now. A setting that is not one of the three is Light, as Desk treats it.
export function resolveTheme(setting, prefersDark) {
	if (setting === "Dark") return "dark";
	if (setting === "Automatic") return prefersDark ? "dark" : "light";
	return "light";
}

export function setTheme(setting, { root = document.documentElement, matchMedia = window.matchMedia?.bind(window) } = {}) {
	const known = THEMES.includes(setting) ? setting : "Light";
	const prefersDark = Boolean(matchMedia?.(DARK_QUERY).matches);
	themeSetting.value = known;
	root.setAttribute("data-theme-mode", known.toLowerCase());
	root.setAttribute("data-theme", resolveTheme(known, prefersDark));
}

// Applies an Automatic setting again when the device changes between light and dark. Returns the function that stops it.
export function followDevice({ matchMedia = window.matchMedia?.bind(window), root } = {}) {
	const query = matchMedia?.(DARK_QUERY);
	if (!query?.addEventListener) return () => {};
	const changed = () => themeSetting.value === "Automatic" && setTheme("Automatic", { matchMedia, root });
	query.addEventListener("change", changed);
	return () => query.removeEventListener("change", changed);
}
