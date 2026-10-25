use serde::Deserialize;
use serde_json::Number;

/// A contact field value as the model sends it: text, or a number where a field wants text.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub enum FieldText {
    Text(String),
    Number(Number),
}

impl FieldText {
    pub fn into_text(self) -> String {
        match self {
            Self::Text(text) => text,
            Self::Number(number) => number.to_string(),
        }
    }
}
