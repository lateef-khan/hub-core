use chrono::{DateTime, NaiveDate, NaiveDateTime, NaiveTime, TimeDelta, TimeZone, Utc};
use chrono_tz::Tz;

/// A date as the tools take it, `YYYY-MM-DD`.
pub(crate) fn parse_date(text: &str, field: &str) -> Result<NaiveDate, String> {
    NaiveDate::parse_from_str(text.trim(), "%Y-%m-%d")
        .map_err(|_| format!("{field} must be a date such as 2026-09-30, not {text:?}."))
}

/// The UTC moment a local time is. A time a clock change skips is read as the first moment
/// after the change.
pub(crate) fn local_moment(at: NaiveDateTime, zone: Tz) -> DateTime<Utc> {
    zone.from_local_datetime(&at)
        .earliest()
        .or_else(|| {
            zone.from_local_datetime(&(at + TimeDelta::hours(1)))
                .earliest()
        })
        .map_or_else(|| at.and_utc(), |local| local.with_timezone(&Utc))
}

/// The whole local days `from` to `to`, `to` included, as a UTC start and an end not included.
pub(crate) fn day_range(
    from: &str,
    to: &str,
    zone: Tz,
) -> Result<(DateTime<Utc>, DateTime<Utc>), String> {
    let first = parse_date(from, "from")?;
    let last = parse_date(to, "to")?;
    if last < first {
        return Err("to must be the same day as from or later.".into());
    }
    let next = last
        .succ_opt()
        .ok_or_else(|| "to is too far in the future.".to_owned())?;
    Ok((
        local_moment(first.and_time(NaiveTime::MIN), zone),
        local_moment(next.and_time(NaiveTime::MIN), zone),
    ))
}

/// A date or a local date-time such as `2026-09-30T14:30`. A date as `from` is the start of
/// that day; as `to`, the end of it.
pub(crate) fn moment(
    text: &str,
    field: &str,
    zone: Tz,
    is_end: bool,
) -> Result<DateTime<Utc>, String> {
    let text = text.trim();
    if let Ok(at) = NaiveDateTime::parse_from_str(text, "%Y-%m-%dT%H:%M")
        .or_else(|_| NaiveDateTime::parse_from_str(text, "%Y-%m-%dT%H:%M:%S"))
    {
        return Ok(local_moment(at, zone));
    }
    let date = parse_date(text, field)
        .map_err(|_| format!("{field} must be a date such as 2026-09-30 or a time such as 2026-09-30T14:30, not {text:?}."))?;
    let day = if is_end {
        date.succ_opt()
            .ok_or_else(|| format!("{field} is too far in the future."))?
    } else {
        date
    };
    Ok(local_moment(day.and_time(NaiveTime::MIN), zone))
}

#[cfg(test)]
mod tests {
    use chrono_tz::America::Chicago;

    use super::*;

    fn at(utc: &str) -> DateTime<Utc> {
        utc.parse().unwrap()
    }

    #[test]
    fn local_days_start_at_local_midnight_and_the_last_day_is_included() {
        // Chicago is 5 hours behind UTC in September (daylight time).
        let range = day_range("2026-09-01", "2026-09-30", Chicago).unwrap();

        assert_eq!(
            range,
            (at("2026-09-01T05:00:00Z"), at("2026-10-01T05:00:00Z"))
        );
    }

    #[test]
    fn a_day_the_clocks_go_back_is_25_hours() {
        // 2026-11-01 is the day Chicago leaves daylight time.
        let (start, end) = day_range("2026-11-01", "2026-11-01", Chicago).unwrap();

        assert_eq!(end - start, TimeDelta::hours(25));
    }

    #[test]
    fn to_before_from_and_a_bad_date_are_refused() {
        assert!(day_range("2026-09-02", "2026-09-01", Chicago).is_err());
        assert_eq!(
            day_range("30/09/2026", "2026-09-30", Chicago).unwrap_err(),
            "from must be a date such as 2026-09-30, not \"30/09/2026\"."
        );
    }

    #[test]
    fn a_moment_is_a_local_time_or_a_whole_day() {
        assert_eq!(
            moment("2026-09-30T10:00", "from", Chicago, false).unwrap(),
            at("2026-09-30T15:00:00Z")
        );
        assert_eq!(
            moment("2026-09-30", "to", Chicago, true).unwrap(),
            at("2026-10-01T05:00:00Z")
        );
    }
}
