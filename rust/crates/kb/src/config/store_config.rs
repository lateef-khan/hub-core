use serde::Deserialize;

use super::QdrantConfig;

/// Where the cards are stored. `kind` picks the store; Qdrant is the only one built.
#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
pub enum StoreConfig {
    Qdrant(QdrantConfig),
}
