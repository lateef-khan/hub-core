//! The real store: Qdrant for the cards, OpenAI for the question's vector.

mod qdrant_store;
mod utils;

pub use qdrant_store::QdrantStore;
