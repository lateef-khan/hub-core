// License: MIT
// The contractor's Finish form (hub_erp/service/contractors/portal.py `finish_visit`). The server holds the same rules and has the last
// word; these let the page say what is missing before the call, and build the call's arguments. No Vue, so a test reads them as they are.
import { __ } from "../../../shared/i18n.js";

export const HOURS_STEP = 0.25;
export const MAX_HOURS = 24;
export const PHOTO_TYPES = "image/jpeg,image/png,image/heic,image/heif,.jpg,.jpeg,.png,.heic,.heif";

// Hours on site: more than none, at most a day, in quarter hours. `text` is what the person typed.
export function hoursValid(text) {
	const hours = Number(text);
	return String(text ?? "").trim() !== "" && hours > 0 && hours <= MAX_HOURS && Number.isInteger(hours / HOURS_STEP);
}

// What is still missing from the form, in the order the form asks for it, or "" when it can be sent. `job.show_hours` says whether
// the company asks for hours. A job the office sent back keeps the customer's signature (`job.signed`): the customer need not sign again.
export function finishProblem(job, form) {
	if (!form.completionStatus) return __("Choose how the job ended.");
	if (!form.workDone.trim()) return __("Write what was done.");
	if (job.show_hours && !hoursValid(form.hours)) return __("Write the hours on site: up to {0}, in steps of {1}.", [MAX_HOURS, HOURS_STEP]);
	if (form.customerNotPresent) return form.notPresentReason.trim() ? "" : __("Say why the customer was not there.");
	if (!form.signedBy.trim()) return __("Write the customer's name.");
	if (!form.signature && !job.signed) return __("The customer must sign.");
	return "";
}

// What `finish_visit` takes. A customer who was not there sends no name and no signature.
export function finishArguments(job, form, installed) {
	return {
		task: job.name,
		completion_status: form.completionStatus,
		work_done: form.workDone,
		hours: job.show_hours ? Number(form.hours) : undefined,
		parts_installed: [...installed],
		other_parts_used: form.otherPartsUsed,
		customer_not_present: form.customerNotPresent ? 1 : 0,
		not_present_reason: form.customerNotPresent ? form.notPresentReason : undefined,
		signed_by: form.customerNotPresent ? undefined : form.signedBy,
		signature: form.customerNotPresent ? undefined : form.signature || undefined,
	};
}
