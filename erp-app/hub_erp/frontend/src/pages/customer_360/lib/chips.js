// License: MIT
// The small marks of the Customer 360 page: what a unit's coverage says, the work open on it, and the step it offers.
// `t` is Desk's `__` (text, then the values for {0}, {1}), and `formatDate` writes an ISO day as the user's date.

const STEP_LABELS = { make_claim: "Make claim", start_rma: "Start RMA" };

// "Parts until 07-22-2028", "Labor ended 07-23-2027" or "Labor not covered".
function coverageLine(kind, covered, until, t, formatDate) {
	if (covered) return t("{0} until {1}", [kind, formatDate(until)]);
	if (until) return t("{0} ended {1}", [kind, formatDate(until)]);
	return t("{0} not covered", [kind]);
}

// One chip for a unit: green when parts and labor are both covered, blue when one is, orange once both ended, gray when the
// unit was never covered. `title` holds the two lines, with their dates.
export function coverageChip(unit, t, formatDate) {
	const parts = Boolean(unit.parts_covered);
	const labor = Boolean(unit.labor_covered);
	const title = [
		coverageLine(t("Parts"), parts, unit.parts_covered_until, t, formatDate),
		coverageLine(t("Labor"), labor, unit.labor_covered_until, t, formatDate),
	].join(" · ");
	if (parts && labor) return { theme: "green", text: t("Covered"), title };
	if (parts || labor) return { theme: "blue", text: t("Partly covered"), title };
	if (unit.parts_covered_until || unit.labor_covered_until) return { theme: "amber", text: t("Out of warranty"), title };
	return { theme: "gray", text: t("Not covered"), title };
}

// The open work on a unit as chips, each a link to its document: its case, its claim, its return.
export function workChips(machine, t) {
	const chips = [];
	if (machine.case) chips.push({ theme: "blue", text: t("Case {0}", [machine.case.name]), doctype: "Issue", name: machine.case.name });
	if (machine.claim) chips.push({ theme: "blue", text: t("Claim {0}", [machine.claim.name]), doctype: "Warranty Claim", name: machine.claim.name });
	if (machine.rma) chips.push({ theme: "violet", text: t("RMA {0}", [machine.rma.name]), doctype: "RMA", name: machine.rma.name });
	return chips;
}

// The button of a unit's next step, or none.
export function stepLabel(step, t) {
	return step && STEP_LABELS[step.action] ? t(STEP_LABELS[step.action]) : "";
}

// The "Right now" rows: the label and the count of each, in the order of the card.
export function nowRows(now, t) {
	return [
		{ key: "cases", label: t("Open cases"), count: now.cases },
		{ key: "visits", label: t("Visits booked"), count: now.visits },
		{ key: "draft_rmas", label: t("Draft RMAs"), count: now.draft_rmas },
		{ key: "orders", label: t("Open orders"), count: now.orders },
	];
}
