//! Settings for every Hub program, read from the environment.

mod answerer;
mod settings_error;
pub mod telemetry;

pub use answerer::Answerer;
pub use settings_error::SettingsError;

use figment::providers::{Env, Serialized};
use figment::value::{Dict, Value};
use figment::{Figment, error::Kind};
use serde::de::DeserializeOwned;

/// Reads `T` from the environment variables that start with `prefix`.
///
/// A field `b` read with the prefix `TEST_` comes from `TEST_B`. A missing
/// required field gives [`SettingsError::Missing`] with that variable's name.
///
/// A blank value counts as not set: with one service, compose passes every variable, and the
/// ones nobody filled in arrive as empty text.
///
/// Every value is kept as the text it was written as, and only turned into a number or a yes/no
/// for a field of that type. figment's own guess would turn an id such as `0123` into the
/// number 123.
pub fn load<T: DeserializeOwned>(prefix: &str) -> Result<T, SettingsError> {
    let values: Dict = Env::prefixed(prefix)
        .iter()
        .filter(|(_, value)| !value.trim().is_empty())
        .map(|(name, value)| (name.into_string(), Value::from(value)))
        .collect();
    Figment::from(Serialized::defaults(values))
        .extract_lossy()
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
