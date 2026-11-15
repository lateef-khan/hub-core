// License: MIT
// What the list shows of each row of a coverage view: the day the component is covered until, the days left, and its status as a
// badge. `t` is Desk's `__`, `formatDate` writes an ISO day as the user's date and `formatNumber` writes a whole number as the user's
// number. The days left come from the server, counted from today whatever day the status is for. A component covered for life says
// Lifetime in the two cells beside, so its days left are empty; one with no day left today, or never covered, has a dash.

export function coverageRows(rows, t, formatDate, formatNumber) {
	return rows.map((row) => ({
		component: row.component,
		until: untilOf(row, t, formatDate),
		daysLeft: daysLeftOf(row, formatNumber),
		ended: !row.covered,
		badge: badgeOf(row, t),
	}));
}

function untilOf(row, t, formatDate) {
	if (row.lifetime) return t("Lifetime");
	return row.covered_until ? formatDate(row.covered_until) : "";
}

function daysLeftOf(row, formatNumber) {
	if (row.days_left != null) return formatNumber(row.days_left);
	return row.lifetime ? "" : "–";
}

function badgeOf(row, t) {
	if (!row.covered) return { theme: "gray", label: t("Ended") };
	if (row.lifetime) return { theme: "blue", label: t("Lifetime") };
	return { theme: "green", label: t("Covered") };
}
