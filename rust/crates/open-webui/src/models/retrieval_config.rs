use serde::{Deserialize, Serialize};

/// The retrieval settings of Open WebUI (`/api/v1/retrieval/config`) that Hub Core owns. The
/// route writes only the fields it is sent, so every other setting, the embedding engine and
/// model included, stays as it is.
#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct RetrievalConfig {
    /// `token` splits by tokens, an empty text by characters.
    #[serde(
        rename = "TEXT_SPLITTER",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub text_splitter: Option<String>,
    #[serde(
        rename = "CHUNK_SIZE",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub chunk_size: Option<u64>,
    #[serde(
        rename = "CHUNK_OVERLAP",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub chunk_overlap: Option<u64>,
    #[serde(rename = "TOP_K", default, skip_serializing_if = "Option::is_none")]
    pub top_k: Option<u64>,
    /// Files are stored and read whole, with no embedding and no vector database.
    #[serde(
        rename = "BYPASS_EMBEDDING_AND_RETRIEVAL",
        default,
        skip_serializing_if = "Option::is_none"
    )]
    pub bypass_embedding_and_retrieval: Option<bool>,
}
