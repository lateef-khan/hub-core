use serde::Deserialize;

/// How a card names the cards it points to.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Links {
    /// The payload field that lists the linked card ids.
    pub field: String,
    /// Put before a card id to get the text its point id was made from.
    pub prefix: String,
}
