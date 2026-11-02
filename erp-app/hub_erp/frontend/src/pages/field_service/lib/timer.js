// License: MIT
// The visit's timer. It lives in the browser's storage, so a reload, or a phone that sleeps, does not lose it. The clock that
// counts is the phone's; the time that is written to the Timesheet is the server's (`start_visit` gives its start, and
// `log_time` takes its own end), so the two clocks are never mixed.

// The key keeps the name it had on the Desk page "My visits", so a timer started before the move keeps running.
export function timerKey(user, task) {
	return `hub_erp.my_visits.timer.${user}.${task}`;
}

export function createTimer(storage, key, now = Date.now) {
	const read = () => {
		try {
			const saved = JSON.parse(storage.getItem(key));
			return saved && typeof saved.startedAt === "string" && Number.isFinite(saved.startedMs) ? saved : null;
		} catch {
			return null;
		}
	};
	return {
		// `{startedAt, startedMs}` while the timer runs, else null. `startedAt` is the server's start.
		running: read,
		start(startedAt) {
			storage.setItem(key, JSON.stringify({ startedAt, startedMs: now() }));
		},
		elapsed() {
			const saved = read();
			return saved ? now() - saved.startedMs : 0;
		},
		clear() {
			storage.removeItem(key);
		},
	};
}
