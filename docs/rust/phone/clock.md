# clock tool

`clock` has no settings and is always on. `POST /clock/open_now` on the private port answers whether a
team is open now, from the real clock, so no model works out a day or a time itself. Hub Core's Python
tool `clock.py` (`open_now`) posts to it; an agent lists it under `python_tools`. The schedule comes from
the agent's own documents, and the program knows no company's hours.

```json
{
  "time_zone": "America/Chicago",
  "week": { "mon": "09:00-17:00", "tue": "09:00-17:00", "wed": "09:00-17:00", "thu": "09:00-17:00", "fri": "09:00-17:00" },
  "closed": [{ "date": "2026-11-26", "name": "Thanksgiving" }, "2026-12-25"],
  "special": [{ "date": "2026-12-31", "hours": "09:00-12:00", "name": "New Year's Eve" }]
}
```

- `time_zone` is an IANA name; daylight time follows by itself (`chrono-tz`).
- `week` has the keys `mon` to `sun`, each `HH:MM-HH:MM` in 24 hours. A weekday that is not there is closed.
- `closed` days are closed all day. An entry is `{ date, name }` or the bare date; `name` is optional.
  `closed` is required, so forgotten holidays are an error; `[]` says there are none.
- `special` days have their own hours in place of the weekday's; `name` is optional.
- `now` (an RFC 3339 time) is optional and is for tests; without it the answer is for the real time.

The answer is 200:

```json
{ "open": false, "time_zone": "America/Chicago", "now": "Thursday 10:00",
  "today": "closed (Thanksgiving)", "next_opening": "Monday 2026-11-30 09:00" }
```

`today` is the hours, or `closed`, each with the holiday's or special day's name in brackets when it has
one. `next_opening` skips the holidays and is none when the schedule is never open. `opens_in_minutes`
is there only when it opens later today. An input that cannot be used (an unknown time zone, hours that
close before they open, an unknown weekday key, no `closed`, a date in `closed` and in `special`) is a 422 with
`{ "error": "..." }` that says what to fix.
