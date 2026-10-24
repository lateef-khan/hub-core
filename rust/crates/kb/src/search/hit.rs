use serde_json::Value;

/// A card as the store holds it.
#[derive(Debug, Clone, PartialEq)]
pub struct Hit {
    /// The store's point id.
    pub id: String,
    pub payload: Value,
}
