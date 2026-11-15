use regex::Regex;
use serde::{Deserialize, Deserializer};

/// Which text is an internal extension the model may put a call through to. The pattern must
/// match all of the text, so `[0-9]{3,5}` does not let `+12015550100` through by matching a part.
#[derive(Debug, Clone)]
pub struct ExtensionPattern(Regex);

/// Three to five digits.
const DEFAULT: &str = "[0-9]{3,5}";

impl ExtensionPattern {
    /// The pattern as the company wrote it; an error says what is wrong with that text.
    pub fn new(pattern: &str) -> Result<Self, String> {
        Regex::new(pattern)
            .and_then(|_| Regex::new(&format!("^(?:{pattern})$")))
            .map(Self)
            .map_err(|error| {
                format!("extension_pattern {pattern:?} is not a regular expression: {error}")
            })
    }

    pub fn allows(&self, extension: &str) -> bool {
        self.0.is_match(extension)
    }
}

impl Default for ExtensionPattern {
    fn default() -> Self {
        Self::new(DEFAULT).expect("the default pattern is valid")
    }
}

impl<'de> Deserialize<'de> for ExtensionPattern {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let pattern = String::deserialize(deserializer)?;
        Self::new(&pattern).map_err(serde::de::Error::custom)
    }
}
