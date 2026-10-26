use serde::{Deserialize, Deserializer, de::Error};

/// A phone number setting in E.164. The environment reader takes `+12015550100` for a number
/// and drops the plus, so a number is read back with its plus.
pub(super) fn phone_number<'de, D: Deserializer<'de>>(deserializer: D) -> Result<String, D::Error> {
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum Setting {
        Number(u64),
        Text(String),
    }

    let digits: String = match Setting::deserialize(deserializer)? {
        Setting::Number(number) => number.to_string(),
        Setting::Text(text) => text.chars().filter(char::is_ascii_digit).collect(),
    };
    if (8..=15).contains(&digits.len()) {
        Ok(format!("+{digits}"))
    } else {
        Err(D::Error::custom(
            "not a phone number: expected 8 to 15 digits",
        ))
    }
}
