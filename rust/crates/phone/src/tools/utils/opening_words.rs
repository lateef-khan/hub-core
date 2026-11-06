use chatwoot::models::OfficeHours;

/// Under this many minutes the opening is also told as "in about N minutes".
const SOON: u32 = 60;

/// When the closed office opens, for the model to tell the caller. An opening later the same day
/// gives the time with its time zone, and the minutes when they are few; the weekday and the date
/// are left out, because a caller who hears them takes the opening for another day. An opening on
/// another day gives the weekday, date and time as the hours read them.
pub fn opening_words(hours: &OfficeHours) -> String {
    let Some(opening) = hours.next_opening.as_deref() else {
        return "on the next working day".to_owned();
    };
    let Some(minutes) = hours.opens_in_minutes else {
        return opening.to_owned();
    };

    let time = opening.rsplit(' ').next().unwrap_or(opening);
    let zone = &hours.time_zone;
    if minutes < SOON {
        let unit = if minutes == 1 { "minute" } else { "minutes" };
        format!("in about {minutes} {unit}, today at {time} ({zone} time zone)")
    } else {
        format!("today at {time} ({zone} time zone)")
    }
}

#[cfg(test)]
mod tests {
    use chatwoot::models::OfficeHours;

    use super::opening_words;

    fn closed(next_opening: Option<&str>, opens_in_minutes: Option<u32>) -> OfficeHours {
        OfficeHours {
            open: false,
            time_zone: "America/Chicago".into(),
            now: "Friday 08:44".into(),
            today: "09:00-17:00".into(),
            next_opening: next_opening.map(str::to_owned),
            opens_in_minutes,
        }
    }

    // The case of call C: Friday 08:44 in Chicago, opening at 09:00 the same morning.
    #[test]
    fn an_opening_soon_today_gives_the_minutes_and_the_time_with_its_zone() {
        let hours = closed(Some("Friday 2026-11-06 09:00"), Some(16));

        assert_eq!(
            opening_words(&hours),
            "in about 16 minutes, today at 09:00 (America/Chicago time zone)"
        );
    }

    #[test]
    fn an_opening_hours_away_today_gives_the_time_with_its_zone() {
        let hours = closed(Some("Friday 2026-11-06 09:00"), Some(135));

        assert_eq!(
            opening_words(&hours),
            "today at 09:00 (America/Chicago time zone)"
        );
    }

    #[test]
    fn one_minute_is_not_plural() {
        let hours = closed(Some("Friday 2026-11-06 09:00"), Some(1));

        assert_eq!(
            opening_words(&hours),
            "in about 1 minute, today at 09:00 (America/Chicago time zone)"
        );
    }

    #[test]
    fn an_opening_on_another_day_keeps_the_weekday_and_date() {
        let hours = closed(Some("Monday 2026-10-26 09:00"), None);

        assert_eq!(opening_words(&hours), "Monday 2026-10-26 09:00");
    }

    #[test]
    fn no_opening_says_the_next_working_day() {
        assert_eq!(
            opening_words(&closed(None, None)),
            "on the next working day"
        );
    }
}
