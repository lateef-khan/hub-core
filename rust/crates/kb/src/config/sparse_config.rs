use serde::Deserialize;

/// The keyword vector of each card, searched beside the dense one.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SparseConfig {
    /// The name of the sparse vector the cards are searched by.
    pub vector: String,
    /// The model Qdrant uses to turn the question into a sparse vector, such as `qdrant/bm25`.
    pub model: String,
}
