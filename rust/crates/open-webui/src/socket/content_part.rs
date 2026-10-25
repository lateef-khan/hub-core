use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

/// One part of a message output item.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub(crate) enum ContentPart {
    OutputText {
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        text: String,
    },
    /// A refusal or another kind of part, which is not answer text.
    #[serde(other)]
    Other,
}
