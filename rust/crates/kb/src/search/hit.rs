use std::collections::HashMap;

use qdrant_client::qdrant::Value;

/// A card as the store holds it.
#[derive(Debug, Clone, PartialEq)]
pub struct Hit {
    /// The store's point id.
    pub id: String,
    /// The card's fields. Where each one is comes from the company's YAML file, so this is
    /// Qdrant's own value tree, not a struct.
    pub payload: HashMap<String, Value>,
}
