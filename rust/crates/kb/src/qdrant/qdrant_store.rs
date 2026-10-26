use std::sync::Arc;

use qdrant_client::Qdrant;
use qdrant_client::qdrant::{GetPointsBuilder, PointId};
use secrecy::{ExposeSecret, SecretString};
use uuid::Uuid;

use crate::config::{Config, QdrantConfig};
use crate::embedder::Embedder;
use crate::search::{Hit, SearchRequest, Store, StoreError};

use super::utils::{point_id, query_points};

pub struct QdrantStore<E> {
    client: Qdrant,
    embedder: E,
    qdrant: QdrantConfig,
    config: Arc<Config>,
}

impl<E> std::fmt::Debug for QdrantStore<E> {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("QdrantStore")
            .field("collection", &self.qdrant.collection)
            .finish_non_exhaustive()
    }
}

impl<E: Embedder> QdrantStore<E> {
    pub fn new(
        qdrant: QdrantConfig,
        key: &SecretString,
        embedder: E,
        config: Arc<Config>,
    ) -> Result<Self, StoreError> {
        let client = Qdrant::from_url(&qdrant.url)
            .api_key(key.expose_secret())
            .build()
            .map_err(|error| StoreError::Query(error.to_string()))?;
        Ok(Self {
            client,
            embedder,
            qdrant,
            config,
        })
    }
}

impl<E: Embedder> Store for QdrantStore<E> {
    async fn embed(&self, text: &str) -> Result<Vec<f32>, StoreError> {
        self.embedder.embed(text).await
    }

    async fn search(&self, request: &SearchRequest) -> Result<Vec<Hit>, StoreError> {
        let response = self
            .client
            .query(query_points(&self.config, &self.qdrant, request))
            .await
            .map_err(|error| StoreError::Query(error.to_string()))?;
        Ok(response
            .result
            .into_iter()
            .map(|point| Hit {
                id: point_id(point.id),
                payload: point.payload,
            })
            .collect())
    }

    async fn fetch(&self, ids: &[Uuid]) -> Result<Vec<Hit>, StoreError> {
        let ids: Vec<PointId> = ids.iter().map(|id| PointId::from(id.to_string())).collect();
        let response = self
            .client
            .get_points(GetPointsBuilder::new(&self.qdrant.collection, ids).with_payload(true))
            .await
            .map_err(|error| StoreError::Query(error.to_string()))?;
        Ok(response
            .result
            .into_iter()
            .map(|point| Hit {
                id: point_id(point.id),
                payload: point.payload,
            })
            .collect())
    }
}
