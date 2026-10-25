use secrecy::SecretString;
use std::fmt::Display;
use std::str::FromStr;

use serde::de::Error;
use serde::{Deserialize, Deserializer};

/// A setting that an env file may leave blank: `KEY=` means "not set".
pub(in crate::settings) fn blank_as_none<'de, D, T>(deserializer: D) -> Result<Option<T>, D::Error>
where
    D: Deserializer<'de>,
    T: FromStr,
    T::Err: Display,
{
    match Option::<String>::deserialize(deserializer)? {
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
) -> Result<Option<SecretString>, D::Error> {
    // The secret is kept as it was written, spaces and all.
    Ok(Option::<String>::deserialize(deserializer)?
        .filter(|text| !text.trim().is_empty())
        .map(SecretString::from))
}
