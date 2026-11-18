use serde::Deserialize;

use super::Resolve;

/// A payload value the model may narrow a search by.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Facet {
    pub key: String,
    /// What the model reads to decide when to set it.
    pub description: String,
    pub resolve: Option<Resolve>,
    /// Where this facet lives in the payload. Without it, the config's `facet_path` with `{key}`.
    pub path: Option<String>,
    /// A card value that stands for every value of this facet (for example `*`). A search for one
    /// value then also finds the cards that carry this one. Without it, only the exact value matches.
    pub fits_all: Option<String>,
}
