// License: MIT
// The colors of the charts' fixed series, from the Hub Core theme (public/css/hub_desk_theme.css): job runs, API calls,
// failed runs and calls, and the items with no value. They are read as computed values, as the chart library reads its own
// tokens: it parses colors itself, so a `var()` would reach it as text. With no theme set, the page keeps its own colors.
export const NO_THEME = { ok: "#c7c7c7", calls: "#7aa7e8", failed: "#e03636", other: "#c7c7c7" };

export function chartColors(el = document.documentElement) {
	const styles = getComputedStyle(el);
	const read = (name, fallback) => styles.getPropertyValue(name).trim() || fallback;

	return {
		ok: read("--hub-chart-ok", NO_THEME.ok),
		calls: read("--hub-chart-calls", NO_THEME.calls),
		failed: read("--hub-chart-failed", NO_THEME.failed),
		other: read("--hub-chart-other", NO_THEME.other),
	};
}
