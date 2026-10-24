use chrono::{DateTime, Datelike, Duration, NaiveDate, NaiveTime, Utc, Weekday};
use chrono_tz::Tz;

use crate::models::{Inbox, OfficeHours, WorkingHours};

/// The office hours of `inbox` at `now`, in the inbox's own time zone (UTC when it has none
/// or an unknown one). An inbox with working hours off counts as open.
pub fn office_hours(inbox: &Inbox, now: DateTime<Utc>) -> OfficeHours {
    let zone: Tz = inbox
        .timezone
        .as_deref()
        .and_then(|name| name.parse().ok())
        .unwrap_or(Tz::UTC);
    let local = now.with_timezone(&zone);
    let now_text = local.format("%A %H:%M").to_string();
    let time_zone = zone.name().to_owned();

    if !inbox.working_hours_enabled {
        return OfficeHours {
            open: true,
            time_zone,
            now: now_text,
            today: "no hours set".into(),
            next_opening: None,
        };
    }

    let today = day_of(inbox, local.weekday());
    let time = local.time();
    let open = today.is_some_and(|day| is_open(day, time));
    let next_opening = if open {
        None
    } else {
        next_opening(inbox, local.date_naive(), time)
    };
    OfficeHours {
        open,
        time_zone,
        now: now_text,
        today: describe(today),
        next_opening,
    }
}

/// Chatwoot numbers the days from Sunday = 0.
fn day_of(inbox: &Inbox, weekday: Weekday) -> Option<&WorkingHours> {
    let index = weekday.num_days_from_sunday();
    inbox
        .working_hours
        .iter()
        .find(|day| u32::from(day.day_of_week) == index)
}

fn time_of(hour: Option<u32>, minutes: Option<u32>) -> Option<NaiveTime> {
    NaiveTime::from_hms_opt(hour?, minutes.unwrap_or(0), 0)
}

fn is_open(day: &WorkingHours, time: NaiveTime) -> bool {
    if day.closed_all_day {
        return false;
    }
    if day.open_all_day {
        return true;
    }
    match (
        time_of(day.open_hour, day.open_minutes),
        time_of(day.close_hour, day.close_minutes),
    ) {
        (Some(opens), Some(closes)) => opens <= time && time < closes,
        _ => false,
    }
}

/// The first opening after `time` on `date`, looking a week ahead.
fn next_opening(inbox: &Inbox, date: NaiveDate, time: NaiveTime) -> Option<String> {
    (0..=7).find_map(|ahead| {
        let day = date + Duration::days(ahead);
        let hours = day_of(inbox, day.weekday())?;
        if hours.closed_all_day {
            return None;
        }
        let opens = if hours.open_all_day {
            NaiveTime::MIN
        } else {
            time_of(hours.open_hour, hours.open_minutes)?
        };
        if ahead == 0 && opens <= time {
            return None;
        }
        Some(day.and_time(opens).format("%A %Y-%m-%d %H:%M").to_string())
    })
}

fn describe(day: Option<&WorkingHours>) -> String {
    let Some(day) = day else {
        return "closed".into();
    };
    if day.closed_all_day {
        return "closed".into();
    }
    if day.open_all_day {
        return "open all day".into();
    }
    match (
        time_of(day.open_hour, day.open_minutes),
        time_of(day.close_hour, day.close_minutes),
    ) {
        (Some(opens), Some(closes)) => {
            format!("{}-{}", opens.format("%H:%M"), closes.format("%H:%M"))
        }
        _ => "closed".into(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::WorkingHours;

    fn closed(day_of_week: u8) -> WorkingHours {
        WorkingHours {
            day_of_week,
            closed_all_day: true,
            ..WorkingHours::default()
        }
    }

    fn nine_to_five(day_of_week: u8) -> WorkingHours {
        WorkingHours {
            day_of_week,
            open_hour: Some(9),
            open_minutes: Some(0),
            close_hour: Some(17),
            close_minutes: Some(0),
            ..WorkingHours::default()
        }
    }

    fn chicago_week() -> Inbox {
        Inbox {
            id: 1,
            timezone: Some("America/Chicago".into()),
            working_hours_enabled: true,
            working_hours: vec![closed(6), closed(0), nine_to_five(1)],
            ..Inbox::default()
        }
    }

    fn at(utc: &str) -> DateTime<Utc> {
        utc.parse().unwrap()
    }

    #[test]
    fn office_hours_closed_saturday_opens_monday() {
        let answer = office_hours(&chicago_week(), at("2026-10-24T15:00:00Z"));

        assert!(!answer.open);
        assert_eq!(
            answer.next_opening.as_deref(),
            Some("Monday 2026-10-26 09:00")
        );
    }

    #[test]
    fn office_hours_off_means_open() {
        let inbox = Inbox {
            working_hours_enabled: false,
            ..chicago_week()
        };

        let answer = office_hours(&inbox, at("2026-10-24T15:00:00Z"));

        assert!(answer.open);
        assert_eq!(answer.today, "no hours set");
        assert_eq!(answer.next_opening, None);
    }

    #[test]
    fn office_hours_inside_window_is_open() {
        // Monday 10:00 in Chicago, which is on daylight time until 2026-11-01.
        let answer = office_hours(&chicago_week(), at("2026-10-26T15:00:00Z"));

        assert!(answer.open);
        assert_eq!(answer.today, "09:00-17:00");
    }
}
