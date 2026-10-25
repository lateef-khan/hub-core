use serde::Deserialize;

/// One part of a message output item.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub(crate) enum ContentPart {
    OutputText {
        #[serde(default)]
        text: String,
    },
    /// A refusal or another kind of part, which is not answer text.
    #[serde(other)]
    Other,
}
