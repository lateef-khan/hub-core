// License: MIT
// The job list's tabs: the four day groups the server makes (`phone_visit.my_visits`) and the finished jobs, and, for a contractor
// user, the open offers first.
import { __ } from "../../../shared/i18n.js";

export const DONE = "done";
export const OFFERS = "offers";

export function jobTabs(contractor = false) {
	const tabs = [
		{ value: "today", label: __("Today"), },
		{ value: "earlier", label: __("Earlier"), },
		{ value: "later", label: __("Later"), },
		{ value: "unscheduled", label: __("No day planned"), },
		{ value: DONE, label: __("Done"), },
	];
	return contractor ? [{ value: OFFERS, label: __("Offers"), }, ...tabs] : tabs;
}

// A tab in the address that is not one of ours opens Today. Only a contractor user has Offers.
export function tabOf(value, contractor = false) {
	return jobTabs(contractor).some((tab) => tab.value === value) ? value : "today";
}
