use chrono::{DateTime, Datelike, Duration, NaiveDate, NaiveDateTime, NaiveTime, Utc};

use crate::{DayHours, OpenNow, Schedule};

/// How far ahead the next opening is looked for. A year of holidays has no gap this long.
const LOOK_AHEAD_DAYS: i64 = 400;

/// What a date is: the hours, or closed, and the name of the holiday or special day it is.
struct Day<'a> {
    hours: Option<DayHours>,
    name: Option<&'a str>,
}

/// Whether the schedule is open at `now`, in the schedule's time zone.
pub(crate) fn open_now(schedule: &Schedule, now: DateTime<Utc>) -> OpenNow {
    let local = now.with_timezone(&schedule.time_zone);
    let (date, time) = (local.date_naive(), local.time());
    let today = day(schedule, date);
    let open = today.hours.is_some_and(|hours| hours.contains(time));
    let next = if open {
        None
    } else {
        next_opening(schedule, date, time)
    };
    OpenNow {
        open,
        time_zone: schedule.time_zone.name().to_owned(),
        now: local.format("%A %H:%M").to_string(),
        today: describe(&today),
        next_opening: next.map(|(_, opens)| opens.format("%A %Y-%m-%d %H:%M").to_string()),
        opens_in_minutes: next
            .filter(|(ahead, _)| *ahead == 0)
            .map(|(_, opens)| minutes_until(opens.time(), time)),
    }
}

/// A holiday is closed and a special day has its own hours, before the weekday is looked at.
fn day(schedule: &Schedule, date: NaiveDate) -> Day<'_> {
    if let Some(closed) = schedule.closed.iter().find(|closed| closed.date == date) {
        return Day {
            hours: None,
            name: closed.name.as_deref(),
        };
    }
    if let Some(special) = schedule.special.iter().find(|special| special.date == date) {
        return Day {
            hours: Some(special.hours),
            name: special.name.as_deref(),
        };
    }
    Day {
        hours: schedule.week.on(date.weekday()),
        name: None,
    }
}

fn describe(day: &Day<'_>) -> String {
    let text = day
        .hours
        .map_or_else(|| "closed".to_owned(), |hours| hours.text());
    match day.name {
        Some(name) => format!("{text} ({name})"),
        None => text,
    }
}

/// The first opening after `time` on `date`, with how many days ahead it is (0 is later today).
fn next_opening(
    schedule: &Schedule,
    date: NaiveDate,
    time: NaiveTime,
) -> Option<(i64, NaiveDateTime)> {
    (0..=LOOK_AHEAD_DAYS).find_map(|ahead| {
        let candidate = date + Duration::days(ahead);
        let opens = day(schedule, candidate).hours?.opens;
        if ahead == 0 && opens <= time {
            return None;
        }
        Some((ahead, candidate.and_time(opens)))
    })
}

/// Whole minutes from `time` to `opens`, rounded up, so "in about N minutes" is never early.
fn minutes_until(opens: NaiveTime, time: NaiveTime) -> u32 {
    let seconds = (opens - time).num_seconds().max(0);
    u32::try_from((seconds + 59) / 60).unwrap_or(u32::MAX)
}

#[cfg(test)]
mod tests {
    use chrono::DateTime;

    use crate::{OpenNow, Schedule};

    // Chicago is on standard time (UTC-6) until 2027-03-14 02:00, then on daylight time (UTC-5).
    const SCHEDULE: &str = r#"{
        "time_zone": "America/Chicago",
        "week": {
            "mon": "09:00-17:00", "tue": "09:00-17:00", "wed": "09:00-17:00",
            "thu": "09:00-17:00", "fri": "09:00-17:00"
        },
        "closed": [
            { "date": "2026-11-26", "name": "Thanksgiving" },
            { "date": "2026-11-27", "name": "Day after Thanksgiving" },
            { "date": "2026-12-24", "name": "Christmas Eve" },
            { "date": "2026-12-25", "name": "Christmas Day" },
            "2027-01-01"
        ],
        "special": [
            { "date": "2026-12-31", "hours": "09:00-12:00", "name": "New Year's Eve" }
        ]
    }"#;

    fn at(utc: &str) -> OpenNow {
        let now = DateTime::parse_from_rfc3339(utc).unwrap().to_utc();
        serde_json::from_str::<Schedule>(SCHEDULE)
            .unwrap()
            .open_now(now)
            .unwrap()
    }

    // 2026-11-26 is the fourth Thursday of November. 16:00Z is 10:00 in Chicago.
    #[test]
    fn a_holiday_is_closed_all_day_with_its_name_and_the_next_opening_skips_the_holidays() {
        let answer = at("2026-11-26T16:00:00Z");

        assert!(!answer.open);
        assert_eq!(answer.today, "closed (Thanksgiving)");
        assert_eq!(answer.now, "Thursday 10:00");
        assert_eq!(answer.time_zone, "America/Chicago");
        // Friday the 27th is a holiday too, and the weekend is closed.
        assert_eq!(
            answer.next_opening.as_deref(),
            Some("Monday 2026-11-30 09:00")
        );
        assert_eq!(answer.opens_in_minutes, None);
    }

    // 2026-10-24 is a Saturday. 15:00Z is 10:00 in Chicago on daylight time.
    #[test]
    fn a_saturday_is_closed_and_the_office_opens_on_monday() {
        let answer = at("2026-10-24T15:00:00Z");

        assert!(!answer.open);
        assert_eq!(answer.today, "closed");
        assert_eq!(
            answer.next_opening.as_deref(),
            Some("Monday 2026-10-26 09:00")
        );
    }

    // 2027-03-14 is the Sunday the clocks go forward. On Monday the 15th, 13:30Z is 08:30 in
    // Chicago (UTC-5), and 14:00Z is 09:00. With the winter offset (UTC-6) they would be 07:30
    // and 08:00.
    #[test]
    fn the_answer_follows_the_change_to_daylight_time() {
        let before = at("2027-03-15T13:30:00Z");
        let at_opening = at("2027-03-15T14:00:00Z");

        assert!(!before.open);
        assert_eq!(before.now, "Monday 08:30");
        assert_eq!(before.opens_in_minutes, Some(30));
        assert_eq!(
            before.next_opening.as_deref(),
            Some("Monday 2027-03-15 09:00")
        );
        assert!(at_opening.open);
        assert_eq!(at_opening.today, "09:00-17:00");
    }

    // The same Monday a week earlier, 2027-03-08, is still on standard time: 15:00Z is 09:00.
    #[test]
    fn the_answer_follows_standard_time_before_the_change() {
        let answer = at("2027-03-08T15:00:00Z");

        assert!(answer.open);
        assert_eq!(answer.now, "Monday 09:00");
    }

    #[test]
    fn the_office_is_closed_from_the_closing_minute() {
        // Wednesday 2026-11-04, 17:00 in Chicago (standard time) is 23:00Z.
        let answer = at("2026-11-04T23:00:00Z");

        assert!(!answer.open);
        assert_eq!(
            answer.next_opening.as_deref(),
            Some("Thursday 2026-11-05 09:00")
        );
    }

    // 2026-12-24 and 25 are holidays (Thursday, Friday), then the weekend: after closing on
    // Wednesday the 23rd, the office opens on Monday the 28th. 00:00Z on the 24th is 18:00 on
    // the 23rd.
    #[test]
    fn the_next_opening_after_christmas_eve_and_day_is_the_monday_after() {
        let answer = at("2026-12-24T00:00:00Z");

        assert_eq!(answer.now, "Wednesday 18:00");
        assert_eq!(
            answer.next_opening.as_deref(),
            Some("Monday 2026-12-28 09:00")
        );
    }

    // 2026-12-31 is a Thursday with special hours 09:00-12:00. 17:00Z is 11:00 in Chicago.
    #[test]
    fn a_special_day_uses_its_own_hours() {
        let morning = at("2026-12-31T17:00:00Z");
        let afternoon = at("2026-12-31T19:00:00Z");

        assert!(morning.open);
        assert_eq!(morning.today, "09:00-12:00 (New Year's Eve)");
        assert!(!afternoon.open);
        // New Year's Day is a holiday and the weekend is closed: Monday 2027-01-04.
        assert_eq!(
            afternoon.next_opening.as_deref(),
            Some("Monday 2027-01-04 09:00")
        );
    }

    #[test]
    fn a_schedule_that_is_never_open_has_no_next_opening() {
        let schedule: Schedule =
            serde_json::from_str(r#"{ "time_zone": "America/Chicago", "closed": [] }"#).unwrap();

        let answer = schedule
            .open_now("2026-11-30T16:00:00Z".parse().unwrap())
            .unwrap();

        assert!(!answer.open);
        assert_eq!(answer.next_opening, None);
    }

    #[test]
    fn a_date_listed_twice_is_an_error() {
        let schedule: Schedule = serde_json::from_str(
            r#"{ "time_zone": "America/Chicago",
                 "closed": ["2026-12-25"],
                 "special": [{ "date": "2026-12-25", "hours": "09:00-12:00" }] }"#,
        )
        .unwrap();

        let error = schedule
            .open_now("2026-11-30T16:00:00Z".parse().unwrap())
            .unwrap_err();

        assert!(error.contains("2026-12-25"), "{error}");
    }
}
