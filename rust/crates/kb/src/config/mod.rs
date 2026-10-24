//! The YAML file that says where the cards are and how to read them.

mod config_error;
mod embedding_config;
mod facet;
mod fields;
mod links;
mod qdrant_config;
mod resolve;
mod via;

use std::path::Path;

use serde::Deserialize;

pub use config_error::ConfigError;
pub use embedding_config::EmbeddingConfig;
pub use facet::Facet;
pub use fields::Fields;
pub use links::Links;
pub use qdrant_config::QdrantConfig;
pub use resolve::Resolve;
pub use via::Via;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Config {
    /// What the model reads about the `search` tool.
    #[serde(default = "default_description")]
    pub description: String,
    pub qdrant: QdrantConfig,
    pub embeddings: EmbeddingConfig,
    pub fields: Fields,
    pub links: Option<Links>,
    /// A card that scores lower than this does not count as a hit.
    #[serde(default = "default_score_floor")]
    pub score_floor: f32,
    /// How many cards one search returns, before the linked cards.
    #[serde(default = "default_limit")]
    pub limit: u64,
    /// Where a facet lives in the payload; `{key}` stands for the facet's key.
    #[serde(default = "default_facet_path")]
    pub facet_path: String,
    #[serde(default)]
    pub filterable: Vec<Facet>,
}

fn default_description() -> String {
    "Search the knowledge base for what answers the question.".into()
}

fn default_score_floor() -> f32 {
    0.35
}

fn default_limit() -> u64 {
    5
}

fn default_facet_path() -> String {
    "facets.{key}".into()
}

impl Config {
    pub fn load(path: &Path) -> Result<Self, ConfigError> {
        let text = std::fs::read_to_string(path).map_err(|source| ConfigError::Read {
            path: path.to_owned(),
            source,
        })?;
        serde_norway::from_str(&text).map_err(|source| ConfigError::Parse {
            path: path.to_owned(),
            source,
        })
    }

    /// The payload path of the facet `key`.
    pub fn facet_path_of(&self, key: &str) -> String {
        self.facet_path.replace("{key}", key)
    }

    pub fn is_filterable(&self, key: &str) -> bool {
        self.filterable.iter().any(|facet| facet.key == key)
    }
}

#[cfg(test)]
mod tests;
