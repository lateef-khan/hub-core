// License: MIT
// The Customer list (customer_list.js) searches a phone by its digits, and Chatwoot hands it a number in E.164 ("+15125550142").
// This is the number as the search box should hold it. Server side, `phone_digits` keeps every stored number as its digits and, when
// there are more than ten, as its last ten too (service/desk/search.py `digits_of`), so the last ten digits match however the stored
// number was typed.
frappe.provide("hub_erp.service");

// The same length as `NATIONAL_NUMBER_LENGTH` in service/desk/search.py.
const NATIONAL_NUMBER_LENGTH = 10;
// The same as `MIN_DIGITS` in service/customer_360.py: the search reads less than this as a name, not a phone.
const MIN_PHONE_DIGITS = 4;

// The digits of `phone` (its last ten when there are more), or "" for no number or too few digits to search.
hub_erp.service.phone_search_digits = (phone) => {
	const digits = String(phone ?? "").replace(/\D/g, "");

	return digits.length < MIN_PHONE_DIGITS ? "" : digits.slice(-NATIONAL_NUMBER_LENGTH);
};
