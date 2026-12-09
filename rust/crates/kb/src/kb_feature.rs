use std::sync::Arc;

use hub_host::{HostContext, Mount, StartError};
use hub_mcp::HttpOptions;

use crate::config::{Config, ProviderConfig, StoreConfig};
use crate::embedder::OpenAiEmbedder;
use crate::qdrant::QdrantStore;
use crate::search::Searcher;
use crate::server::router;
use crate::settings::{Keys, Settings};

/// The knowledge search as a feature of the hub program.
#[derive(Debug)]
pub struct KbFeature;

impl KbFeature {
    /// The MCP endpoint is `/mcp` on the private routes. Open WebUI is the caller, so nothing
    /// here faces the internet.
    pub async fn start(_ctx: &HostContext) -> Result<Mount, StartError> {
        let settings = Settings::load()?;
        let keys = Keys::load()?;
        let config = Arc::new(Config::load(&settings.config).map_err(StartError::failed)?);
        let ProviderConfig::Openai(provider) = &config.provider;
        let embedder = OpenAiEmbedder::new(provider.clone(), &keys.openai);
        let StoreConfig::Qdrant(qdrant) = &config.store;
        let store = QdrantStore::new(qdrant.clone(), &keys.qdrant, embedder, config.clone())
            .map_err(StartError::failed)?;
        let searcher = Arc::new(Searcher::new(store, config.clone()));
        let options = HttpOptions {
            allowed_hosts: settings.allowed_hosts(),
            token: settings.token,
        };
        Ok(Mount {
            private: Some(router(searcher, &config, options)),
            ..Mount::default()
        })
    }
}
