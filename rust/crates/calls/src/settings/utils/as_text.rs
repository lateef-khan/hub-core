use serde::{Deserialize, Deserializer};

/// What an environment value can be once figment has guessed its type: a long run of digits
/// such as an account key comes as a number.
#[derive(Deserialize)]
#[serde(untagged)]
pub(super) enum Raw {
    Unsigned(u64),
    Signed(i64),
    Text(String),
}

impl Raw {
    pub(super) fn into_text(self) -> String {
        match self {
            Self::Unsigned(number) => number.to_string(),
            Self::Signed(number) => number.to_string(),
            Self::Text(text) => text,
        }
    }
}

/// A text setting that may be all digits.
pub(in crate::settings) fn as_text<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<String, D::Error> {
    Raw::deserialize(deserializer).map(Raw::into_text)
}
