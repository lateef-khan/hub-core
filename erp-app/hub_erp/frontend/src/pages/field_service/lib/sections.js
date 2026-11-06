// License: MIT
// The places a contractor user goes from the side menu (a computer) and the bottom bar (a phone): Jobs, Purchase Orders, Invoices,
// and, on a phone, More (the user menu). A technician has Jobs only, so none of this is theirs. `routes` are the router's screens of
// a place, so the place stays marked while one of its items is open. `short` is the label on the phone's bar.
import { __ } from "../../../shared/i18n.js";

export function sections() {
	return [
		{ name: "jobs", label: __("Jobs"), short: __("Jobs"), icon: "lucide-wrench", routes: ["jobs", "job"] },
		{ name: "orders", label: __("Purchase Orders"), short: __("Orders"), icon: "lucide-clipboard-list", routes: ["orders"] },
		{ name: "invoices", label: __("Invoices"), short: __("Invoices"), icon: "lucide-receipt", routes: ["invoices", "invoice"] },
		{ name: "more", label: __("More"), short: __("More"), icon: "lucide-ellipsis", routes: ["more"], phoneOnly: true },
	];
}

export function sectionOf(routeName) {
	return sections().find((section) => section.routes.includes(routeName))?.name;
}

// The screens only a contractor user has. The router sends anyone else to the job list (main.js).
export const CONTRACTOR_ROUTES = ["orders", "invoices", "invoice", "more"];
