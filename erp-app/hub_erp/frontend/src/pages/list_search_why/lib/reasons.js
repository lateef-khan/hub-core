// License: MIT
// The reasons a row shows before "+n more": a row found many ways stays on one line.
export const SHOWN = 2;

export function shownReasons(reasons) {
	return { parts: reasons.slice(0, SHOWN), more: Math.max(reasons.length - SHOWN, 0) };
}
