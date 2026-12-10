use chrono::{DateTime, NaiveDateTime, Utc};
use serde::{Deserialize, Deserializer};

/// A UTC time that GoTo may send without its zone, such as `2026-12-09T15:47:08.379`. Text
/// that is not a time reads as `None`.
pub(crate) fn optional<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<DateTime<Utc>>, D::Error> {
    Ok(Option::<String>::deserialize(deserializer)?.and_then(|text| parse(&text)))
}

fn parse(text: &str) -> Option<DateTime<Utc>> {
    DateTime::parse_from_rfc3339(text)
        .map(|at| at.with_timezone(&Utc))
        .or_else(|_| {
            NaiveDateTime::parse_from_str(text, "%Y-%m-%dT%H:%M:%S%.f").map(|at| at.and_utc())
        })
        .ok()
}

#[cfg(test)]
mod tests {
    use super::parse;

    #[test]
    fn a_time_without_a_zone_is_utc_and_one_with_a_zone_is_kept() {
        let expected = "2026-12-09T15:47:08.379Z".parse().ok();

        assert_eq!(parse("2026-12-09T15:47:08.379"), expected);
        assert_eq!(parse("2026-12-09T10:47:08.379-05:00"), expected);
        assert_eq!(parse("not a time"), None);
    }
}
