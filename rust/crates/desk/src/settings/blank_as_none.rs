use serde::{Deserialize, Deserializer, de::Error};

/// A number setting that an env file may leave blank: `KEY=` means "not set".
pub(super) fn blank_as_none<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<u64>, D::Error> {
    match Option::<String>::deserialize(deserializer)? {
        Some(text) if !text.trim().is_empty() => {
            text.trim().parse().map(Some).map_err(D::Error::custom)
        }
        _ => Ok(None),
    }
}
