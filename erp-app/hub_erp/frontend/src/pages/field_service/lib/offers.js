// License: MIT
// The Offers tab (hub_erp/service/contractors/offer_portal.py): what an offer says before an Accept, and what the Accept and the
// Decline send. The server holds the rules and has the last word. No Vue, so a test reads them as they are.
import { __ } from "../../../shared/i18n.js";
import { dayLabel } from "./visit.js";
import { serverReason } from "./page_options.js";

export const OFFER_API = "hub_erp.service.contractors.offer_portal";

// The name of the server's refusal of an Accept with no price (`purchase_order.CannotAcceptOnline`). Frappe sends it as `exc_type`.
export const CANNOT_ACCEPT_ONLINE = "CannotAcceptOnline";

// Why a contractor says no: the server keeps these words in the offer's note (`offer_flow.DECLINE_REASONS`).
export function declineReasons() {
	return ["Too far", "Too busy", "No skill", "Price", "Other"].map((value) => ({ value, label: __(value) }));
}

// "Accept this job? Please visit by Nov 10, 2026." The day is left out when the office gave none.
export function acceptQuestion(offer) {
	const day = dayLabel(offer.visit_by);
	return day ? __("Accept this job? Please visit by {0}.", [day]) : __("Accept this job?");
}

// "Pay estimate: $142.50 (1.5 h × $95.00)". Empty when the contractor's pricing gives no estimate.
export function payLine(offer) {
	if (!offer.estimate) return "";
	return offer.estimate_basis ? __("Pay estimate: {0} ({1})", [offer.estimate, offer.estimate_basis]) : __("Pay estimate: {0}", [offer.estimate]);
}

export const acceptArguments = (offer) => ({ offer: offer.name, accepted: 1 });

// The server's own sentence for an Accept it refused for no price, or "" for any other refusal. A failed call is rejected with the
// response, or with the request that holds it as `responseJSON`.
export function cannotAcceptText(failure) {
	const response = failure?.responseJSON ?? failure;

	return response?.exc_type === CANNOT_ACCEPT_ONLINE ? serverReason(response) : "";
}

// A decline may have a reason, a note, both, or neither.
export const declineArguments = (offer, reason, note) => ({ offer: offer.name, accepted: 0, reason: reason || undefined, note: note.trim() || undefined });
