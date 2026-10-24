use serde::{Deserialize, Deserializer, de::Error};

/// A number setting that an env file may leave blank: `KEY=` means "not set".
pub(super) fn blank_as_none<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<u64>, D::Error> {
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum Setting {
        Number(u64),
        Text(String),
    }

    match Option::<Setting>::deserialize(deserializer)? {
        None => Ok(None),
        Some(Setting::Number(number)) => Ok(Some(number)),
        Some(Setting::Text(text)) if text.trim().is_empty() => Ok(None),
        Some(Setting::Text(text)) => text.trim().parse().map(Some).map_err(D::Error::custom),
    }
}
