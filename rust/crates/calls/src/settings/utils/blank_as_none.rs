use std::fmt::Display;
use std::str::FromStr;

use serde::de::Error;
use serde::{Deserialize, Deserializer};

use super::as_text::Raw;

/// A setting that an env file may leave blank: `KEY=` means "not set".
pub(in crate::settings) fn blank_as_none<'de, D, T>(deserializer: D) -> Result<Option<T>, D::Error>
where
    D: Deserializer<'de>,
    T: FromStr,
    T::Err: Display,
{
    match Option::<Raw>::deserialize(deserializer)?.map(Raw::into_text) {
        Some(text) if !text.trim().is_empty() => text
            .trim()
            .parse()
            .map(Some)
            .map_err(|error: T::Err| D::Error::custom(error)),
        _ => Ok(None),
    }
}

/// A secret that an env file may leave blank.
pub(in crate::settings) fn blank_secret<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<goto::Secret>, D::Error> {
    // The secret is kept as it was written, spaces and all.
    Ok(Option::<Raw>::deserialize(deserializer)?
        .map(Raw::into_text)
        .filter(|text| !text.trim().is_empty())
        .map(goto::Secret::new))
}
