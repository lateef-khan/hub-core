// License: MIT
// What the list shows of each row of a coverage view: the day the component is covered until, and its status as a badge.
// `t` is Desk's `__`, and `formatDate` writes an ISO day as the user's date.

export function coverageRows(rows, t, formatDate) {
	return rows.map((row) => ({
		component: row.component,
		until: row.lifetime ? t("Lifetime") : row.covered_until ? formatDate(row.covered_until) : "",
		ended: !row.covered,
		badge: badgeOf(row, t),
	}));
}

function badgeOf(row, t) {
	if (!row.covered) return { theme: "gray", label: t("Ended") };
	if (row.lifetime) return { theme: "blue", label: t("Lifetime") };
	return { theme: "green", label: t("Covered") };
}
