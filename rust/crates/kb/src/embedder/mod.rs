//! The swap point for the embeddings: who turns a question into the vector the store is searched
//! by.

mod open_ai_embedder;

use std::future::Future;

use crate::search::StoreError;

pub use open_ai_embedder::OpenAiEmbedder;

/// Makes the vector of a text. OpenAI is the only provider built.
pub trait Embedder: Send + Sync + 'static {
    fn embed(&self, text: &str) -> impl Future<Output = Result<Vec<f32>, StoreError>> + Send;
}
