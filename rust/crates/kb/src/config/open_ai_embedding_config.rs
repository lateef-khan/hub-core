use serde::Deserialize;

/// The OpenAI embedding model the cards were stored with.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OpenAiEmbeddingConfig {
    pub model: String,
    pub dimensions: u32,
}
