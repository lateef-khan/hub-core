mod openai_config;

use openai_config::OpenAiConfig;

use crate::models::{ApiType, OpenAiConnection};
use crate::{Error, OpenWebUiClient};

/// The AI connections of the admin settings. Reading them needs an administrator's token.
#[derive(Debug, Clone, Copy)]
pub struct OpenAiConnections<'a> {
    client: &'a OpenWebUiClient,
}

impl<'a> OpenAiConnections<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// Every connection, in Open WebUI's order. A connection that names no API type uses chat
    /// completions, as Open WebUI does.
    pub async fn list(&self) -> Result<Vec<OpenAiConnection>, Error> {
        let config: OpenAiConfig = self
            .client
            .get(self.client.url(&["openai", "config"]))
            .await?;
        Ok(config
            .urls
            .into_iter()
            .enumerate()
            .map(|(index, url)| {
                let saved = config
                    .configs
                    .get(&index.to_string())
                    .or_else(|| config.configs.get(&url));
                let api_type = match saved.and_then(|saved| saved.api_type.as_deref()) {
                    Some("responses") => ApiType::Responses,
                    _ => ApiType::ChatCompletions,
                };
                OpenAiConnection {
                    index,
                    url,
                    api_type,
                }
            })
            .collect())
    }
}
