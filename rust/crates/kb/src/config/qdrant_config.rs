use serde::Deserialize;

/// Where the cards are stored.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct QdrantConfig {
    /// The gRPC address of Qdrant, port 6334 by default.
    pub url: String,
    pub collection: String,
    /// The name of the vector the cards are searched by.
    pub vector: String,
}
