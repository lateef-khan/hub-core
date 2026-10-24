use serde::Deserialize;

/// Payload paths of a card. A dotted path such as `source.title` walks into a nested object.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Fields {
    /// The text the model reads.
    pub body: String,
    /// The word-indexed text a code must appear in.
    pub lexical: Option<String>,
    pub source: Option<String>,
    pub locator: Option<String>,
}
