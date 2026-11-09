// License: MIT
// The places a contractor user goes from the row of tabs at the top of the page: Jobs, Purchase Orders and Invoices. A technician has
// Jobs only, so none of this is theirs. `routes` are the router's screens of a place, so the place stays marked while one of its
// items is open.
import { __ } from "../../../shared/i18n.js";

export function sections() {
	return [
		{ name: "jobs", label: __("Jobs"), routes: ["jobs", "job"] },
		{ name: "orders", label: __("Purchase Orders"), routes: ["orders"] },
		{ name: "invoices", label: __("Invoices"), routes: ["invoices", "invoice"] },
	];
}

export function sectionOf(routeName) {
	return sections().find((section) => section.routes.includes(routeName))?.name;
}

// The screens only a contractor user has. The router sends anyone else to the job list (main.js).
export const CONTRACTOR_ROUTES = ["orders", "invoices", "invoice"];
