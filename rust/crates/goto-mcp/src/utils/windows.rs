use chrono::{DateTime, TimeDelta, Utc};

/// GoTo's call list takes at most 31 days per ask.
const LONGEST: TimeDelta = TimeDelta::days(31);

/// `start..end` cut into windows of at most 31 days, in order, each ending where the next starts.
pub(crate) fn windows(
    start: DateTime<Utc>,
    end: DateTime<Utc>,
) -> Vec<(DateTime<Utc>, DateTime<Utc>)> {
    let mut windows = Vec::new();
    let mut from = start;
    while from < end {
        let to = (from + LONGEST).min(end);
        windows.push((from, to));
        from = to;
    }
    windows
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(utc: &str) -> DateTime<Utc> {
        utc.parse().unwrap()
    }

    #[test]
    fn ninety_days_are_three_windows_of_31_31_and_28_days() {
        let windows = windows(at("2026-01-01T00:00:00Z"), at("2026-04-01T00:00:00Z"));

        assert_eq!(
            windows,
            [
                (at("2026-01-01T00:00:00Z"), at("2026-02-01T00:00:00Z")),
                (at("2026-02-01T00:00:00Z"), at("2026-03-04T00:00:00Z")),
                (at("2026-03-04T00:00:00Z"), at("2026-04-01T00:00:00Z")),
            ]
        );
    }

    #[test]
    fn exactly_31_days_is_one_window_and_a_day_more_is_two() {
        let start = at("2026-01-01T00:00:00Z");

        assert_eq!(windows(start, at("2026-02-01T00:00:00Z")).len(), 1);
        assert_eq!(
            windows(start, at("2026-02-02T00:00:00Z"))[1],
            (at("2026-02-01T00:00:00Z"), at("2026-02-02T00:00:00Z"))
        );
    }

    #[test]
    fn an_empty_range_has_no_window() {
        let start = at("2026-01-01T00:00:00Z");

        assert!(windows(start, start).is_empty());
    }
}
