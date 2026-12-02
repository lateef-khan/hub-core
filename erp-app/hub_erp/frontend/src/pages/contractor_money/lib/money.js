// License: MIT
// What the Purchase Orders and Invoices screens show, from the server's answers (hub_erp/service/contractors/money.py). No Vue, so a
// test reads it as it is.
import { __ } from "../../../shared/i18n.js";

const MONEY_API = "hub_erp.service.contractors.money";

// A call of `money.py`, by its short name. The page's `call` goes to the job API, so these go through `request`.
export function moneyCall(host, method, args) {
	return host.request(`${MONEY_API}.${method}`, args);
}

// "$145.00": the amount in the document's currency. Written plainly when the server did not name a currency.
export function money(amount, currency, locale) {
	if (!currency) return String(amount ?? 0);
	return new Intl.NumberFormat(locale, { style: "currency", currency }).format(amount ?? 0);
}

// The framework's print view of a document. No format is named, so it prints in the document type's default print format (else Standard),
// and it asks the ERP's own rule whether the person may read the document.
export function printUrl(doctype, name) {
	return `/printview?doctype=${encodeURIComponent(doctype)}&name=${encodeURIComponent(name)}`;
}

// "Dana Ortiz · Treadmill TR-50": the job an order or an invoice is for. The server leaves the customer out of a job the office took
// away, and the job's number stands in. "-" when the money has no job.
export function jobLabel(job) {
	if (!job) return "-";
	return [job.customer_name || job.task, job.unit].filter(Boolean).join(" · ");
}

// "Oct 30, 2026 · check 10233": when and by which check a paid invoice was paid. The word Paid is the row's badge, so it is not
// repeated here. Empty when the server has no date: a Journal Entry paid it, and the badge stands alone.
export function paidOn(invoice, day) {
	if (!invoice.paid_on) return "";

	const paid = day(invoice.paid_on);
	return invoice.check_no ? `${paid} · ${__("check")} ${invoice.check_no}` : paid;
}
