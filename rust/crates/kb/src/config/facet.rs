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
}
