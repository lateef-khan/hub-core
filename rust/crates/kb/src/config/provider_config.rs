use serde::Deserialize;

use super::OpenAiEmbeddingConfig;

/// Who makes the vector of a question. `kind` picks the provider; OpenAI is the only one built.
#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
pub enum ProviderConfig {
    Openai(OpenAiEmbeddingConfig),
}
