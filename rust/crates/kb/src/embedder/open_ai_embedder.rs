use async_openai::Client;
use async_openai::config::OpenAIConfig;
use async_openai::types::embeddings::CreateEmbeddingRequestArgs;
use secrecy::{ExposeSecret, SecretString};

use super::Embedder;
use crate::config::OpenAiEmbeddingConfig;
use crate::search::StoreError;

pub struct OpenAiEmbedder {
    openai: Client<OpenAIConfig>,
    config: OpenAiEmbeddingConfig,
}

impl std::fmt::Debug for OpenAiEmbedder {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("OpenAiEmbedder")
            .field("model", &self.config.model)
            .finish_non_exhaustive()
    }
}

impl OpenAiEmbedder {
    pub fn new(config: OpenAiEmbeddingConfig, key: &SecretString) -> Self {
        Self {
            openai: Client::with_config(OpenAIConfig::new().with_api_key(key.expose_secret())),
            config,
        }
    }
}

impl Embedder for OpenAiEmbedder {
    async fn embed(&self, text: &str) -> Result<Vec<f32>, StoreError> {
        let request = CreateEmbeddingRequestArgs::default()
            .model(self.config.model.clone())
            .input(text)
            .dimensions(self.config.dimensions)
            .build()
            .map_err(|error| StoreError::Embed(error.to_string()))?;
        let response = self
            .openai
            .embeddings()
            .create(request)
            .await
            .map_err(|error| StoreError::Embed(error.to_string()))?;
        response
            .data
            .into_iter()
            .next()
            .map(|embedding| embedding.embedding)
            .ok_or_else(|| StoreError::Embed("OpenAI answered with no embedding".into()))
    }
}
