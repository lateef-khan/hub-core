//! The knowledge search MCP server: one tool, `search`, over a company's knowledge cards in
//! Qdrant.

pub mod config;
mod kb_feature;
pub mod qdrant;
pub mod search;
pub mod server;
pub mod settings;

pub use kb_feature::KbFeature;
