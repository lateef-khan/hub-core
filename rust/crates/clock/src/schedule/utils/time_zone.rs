use chrono_tz::Tz;
use serde::{Deserialize, Deserializer};

/// A time zone by its IANA name, with an error that says what was wrong.
pub(crate) fn time_zone<'de, D: Deserializer<'de>>(deserializer: D) -> Result<Tz, D::Error> {
    let name = String::deserialize(deserializer)?;
    name.parse().map_err(|_| {
        serde::de::Error::custom(format!(
            "{name:?} is not an IANA time zone such as America/Chicago"
        ))
    })
}
