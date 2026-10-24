mod utils;

use reqwest::Method;
use serde::{Deserialize, Serialize};

use crate::models::ToolServerConnection;
use crate::{Error, OpenWebUiClient};

pub(crate) use utils::comma_list;

/// The tool server connections of the admin settings.
#[derive(Debug, Clone, Copy)]
pub struct ToolServers<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Serialize, Deserialize)]
struct Settings {
    #[serde(rename = "TOOL_SERVER_CONNECTIONS")]
    connections: Vec<ToolServerConnection>,
}

impl<'a> ToolServers<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    pub async fn list(&self) -> Result<Vec<ToolServerConnection>, Error> {
        let settings: Settings = self.client.get(self.url()).await?;
        Ok(settings.connections)
    }

    /// Makes `connections` the whole list. A connection left out of it is removed, so a caller
    /// that keeps others reads them with [`ToolServers::list`] first.
    pub async fn set(&self, connections: Vec<ToolServerConnection>) -> Result<(), Error> {
        self.client
            .send_unit(Method::POST, self.url(), &Settings { connections })
            .await
    }

    fn url(&self) -> url::Url {
        self.client.url(&["api", "v1", "configs", "tool_servers"])
    }
}
