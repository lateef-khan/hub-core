// License: MIT
// The job list's tabs: the four day groups the server makes (`phone_visit.my_visits`) and the finished jobs. `short` is the label on a
// phone's bottom bar, where five full labels do not fit.
import { __ } from "../../../shared/i18n.js";

export const DONE = "done";

export function jobTabs() {
	return [
		{ value: "today", label: __("Today"), short: __("Today"), icon: "lucide-calendar-check" },
		{ value: "earlier", label: __("Earlier"), short: __("Earlier"), icon: "lucide-history" },
		{ value: "later", label: __("Later"), short: __("Later"), icon: "lucide-calendar-clock" },
		{ value: "unscheduled", label: __("No day planned"), short: __("No day"), icon: "lucide-calendar-off" },
		{ value: DONE, label: __("Done"), short: __("Done"), icon: "lucide-circle-check" },
	];
}

// A tab in the address that is not one of ours opens Today.
export function tabOf(value) {
	return jobTabs().some((tab) => tab.value === value) ? value : "today";
}
