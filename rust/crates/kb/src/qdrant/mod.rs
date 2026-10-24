//! The real store: Qdrant for the cards, OpenAI for the question's vector.

mod utils;

use std::sync::Arc;

use async_openai::Client;
use async_openai::config::OpenAIConfig;
use async_openai::types::embeddings::CreateEmbeddingRequestArgs;
use qdrant_client::qdrant::{GetPointsBuilder, PointId};
use qdrant_client::{Payload, Qdrant};
use uuid::Uuid;

use crate::config::Config;
use crate::search::{Hit, SearchRequest, Store, StoreError};
use crate::settings::Keys;

use utils::{point_id, query_points};

pub struct QdrantStore {
    qdrant: Qdrant,
    openai: Client<OpenAIConfig>,
    config: Arc<Config>,
}

impl std::fmt::Debug for QdrantStore {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("QdrantStore")
            .field("collection", &self.config.qdrant.collection)
            .finish_non_exhaustive()
    }
}

impl QdrantStore {
    pub fn new(config: Arc<Config>, keys: &Keys) -> Result<Self, StoreError> {
        let qdrant = Qdrant::from_url(&config.qdrant.url)
            .api_key(keys.qdrant.clone())
            .build()
            .map_err(|error| StoreError::Query(error.to_string()))?;
        let openai = Client::with_config(OpenAIConfig::new().with_api_key(keys.openai.clone()));
        Ok(Self {
            qdrant,
            openai,
            config,
        })
    }
}

impl Store for QdrantStore {
    async fn embed(&self, text: &str) -> Result<Vec<f32>, StoreError> {
        let embedding = &self.config.embeddings;
        let request = CreateEmbeddingRequestArgs::default()
            .model(embedding.model.clone())
            .input(text)
            .dimensions(embedding.dimensions)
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

    async fn search(&self, request: &SearchRequest) -> Result<Vec<Hit>, StoreError> {
        let response = self
            .qdrant
            .query(query_points(&self.config, request))
            .await
            .map_err(|error| StoreError::Query(error.to_string()))?;
        Ok(response
            .result
            .into_iter()
            .map(|point| Hit {
                id: point_id(point.id),
                payload: Payload::from(point.payload).into(),
            })
            .collect())
    }

    async fn fetch(&self, ids: &[Uuid]) -> Result<Vec<Hit>, StoreError> {
        let ids: Vec<PointId> = ids.iter().map(|id| PointId::from(id.to_string())).collect();
        let response = self
            .qdrant
            .get_points(
                GetPointsBuilder::new(&self.config.qdrant.collection, ids).with_payload(true),
            )
            .await
            .map_err(|error| StoreError::Query(error.to_string()))?;
        Ok(response
            .result
            .into_iter()
            .map(|point| Hit {
                id: point_id(point.id),
                payload: Payload::from(point.payload).into(),
            })
            .collect())
    }
}
