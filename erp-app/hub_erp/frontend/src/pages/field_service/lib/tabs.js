// License: MIT
// The job list's tabs: the four day groups the server makes (`phone_visit.my_visits`) and the finished jobs, and, for a contractor
// user, the open offers first. `short` is the label on a phone's bottom bar, where full labels do not fit.
import { __ } from "../../../shared/i18n.js";

export const DONE = "done";
export const OFFERS = "offers";

export function jobTabs(contractor = false) {
	const tabs = [
		{ value: "today", label: __("Today"), short: __("Today"), icon: "lucide-calendar-check" },
		{ value: "earlier", label: __("Earlier"), short: __("Earlier"), icon: "lucide-history" },
		{ value: "later", label: __("Later"), short: __("Later"), icon: "lucide-calendar-clock" },
		{ value: "unscheduled", label: __("No day planned"), short: __("No day"), icon: "lucide-calendar-off" },
		{ value: DONE, label: __("Done"), short: __("Done"), icon: "lucide-circle-check" },
	];
	return contractor ? [{ value: OFFERS, label: __("Offers"), short: __("Offers"), icon: "lucide-inbox" }, ...tabs] : tabs;
}

// A tab in the address that is not one of ours opens Today. Only a contractor user has Offers.
export function tabOf(value, contractor = false) {
	return jobTabs(contractor).some((tab) => tab.value === value) ? value : "today";
}
