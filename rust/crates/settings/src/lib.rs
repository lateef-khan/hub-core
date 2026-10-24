//! Settings for every Hub program, read from the environment.

mod settings_error;

pub use settings_error::SettingsError;

use figment::{Figment, error::Kind, providers::Env};
use serde::de::DeserializeOwned;

/// Reads `T` from the environment variables that start with `prefix`.
///
/// A field `b` read with the prefix `TEST_` comes from `TEST_B`. A missing
/// required field gives [`SettingsError::Missing`] with that variable's name.
pub fn load<T: DeserializeOwned>(prefix: &str) -> Result<T, SettingsError> {
    Figment::new()
        .merge(Env::prefixed(prefix))
        .extract()
        .map_err(|error| to_settings_error(prefix, error))
}

fn to_settings_error(prefix: &str, error: figment::Error) -> SettingsError {
    let mut keys = error.path.clone();
    match error.kind {
        Kind::MissingField(field) => {
            keys.push(field.into_owned());
            SettingsError::Missing {
                name: variable_name(prefix, &keys),
            }
        }
        kind => SettingsError::Invalid {
            name: variable_name(prefix, &keys),
            reason: kind.to_string(),
        },
    }
}

fn variable_name(prefix: &str, keys: &[String]) -> String {
    format!("{prefix}{}", keys.join("_")).to_uppercase()
}

#[cfg(test)]
mod tests;
