use reqwest::Method;
use serde::{Deserialize, Serialize};
use serde_with::{DefaultOnNull, serde_as};

use crate::models::TerminalConnection;
use crate::{Error, OpenWebUiClient};

/// The terminal connections of the admin settings (Open Terminal servers).
#[derive(Debug, Clone, Copy)]
pub struct TerminalServers<'a> {
    client: &'a OpenWebUiClient,
}

/// Open WebUI answers `null` until a connection has been saved once.
#[serde_as]
#[derive(Serialize, Deserialize)]
struct Settings {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(rename = "TERMINAL_SERVER_CONNECTIONS", default)]
    connections: Vec<TerminalConnection>,
}

impl<'a> TerminalServers<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    pub async fn list(&self) -> Result<Vec<TerminalConnection>, Error> {
        let settings: Settings = self.client.get(self.url()).await?;
        Ok(settings.connections)
    }

    /// Makes `connections` the whole list. A connection left out of it is removed, so a caller
    /// that keeps others reads them with [`TerminalServers::list`] first. Open WebUI reads each
    /// terminal's API description when it saves, so a terminal that is not running yet has no
    /// tools until the list is saved again.
    pub async fn set(&self, connections: Vec<TerminalConnection>) -> Result<(), Error> {
        self.client
            .send_unit(Method::POST, self.url(), &Settings { connections })
            .await
    }

    fn url(&self) -> url::Url {
        self.client
            .url(&["api", "v1", "configs", "terminal_servers"])
    }
}
