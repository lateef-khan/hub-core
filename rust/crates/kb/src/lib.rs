//! The knowledge search MCP server: one tool, `search`, over a company's knowledge cards. The
//! store (Qdrant) and the embeddings provider (OpenAI) are named in the knowledge base file.

pub mod config;
pub mod embedder;
mod kb_feature;
pub mod qdrant;
pub mod search;
pub mod server;
pub mod settings;

pub use kb_feature::KbFeature;
