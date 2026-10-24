use std::time::Duration;

use serde::de::Error;
use serde::{Deserialize, Deserializer};

use super::as_text::Raw;

fn parse<E: Error>(text: &str) -> Result<Duration, E> {
    humantime::parse_duration(text.trim())
        .map_err(|error| E::custom(format!("{error}; write a unit, such as 10m or 2h")))
}

/// A time such as `10m`, `2h` or `90s`.
pub(in crate::settings) fn duration<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Duration, D::Error> {
    match Raw::deserialize(deserializer)? {
        Raw::Text(text) => parse(&text),
        Raw::Unsigned(_) | Raw::Signed(_) => {
            Err(D::Error::custom("write a unit, such as 10m or 2h"))
        }
    }
}

/// Times separated by commas, such as `30s,1m,1m`. Blank means none.
pub(in crate::settings) fn durations<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Vec<Duration>, D::Error> {
    match Raw::deserialize(deserializer)? {
        Raw::Text(text) => text
            .split(',')
            .filter(|part| !part.trim().is_empty())
            .map(parse)
            .collect(),
        Raw::Unsigned(_) | Raw::Signed(_) => {
            Err(D::Error::custom("write a unit, such as 30s or 1m"))
        }
    }
}
