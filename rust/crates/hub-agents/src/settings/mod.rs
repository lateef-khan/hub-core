//! What the whole program shares, read from the environment as `OPENWEBUI_HUB_*`. A feature's
//! own settings are `OPENWEBUI_<FEATURE>_*` and are read by the feature.

use std::time::Duration;

use hub_settings::SettingsError;
use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

#[derive(Debug, Clone, Deserialize)]
pub struct HubSettings {
    /// Open WebUI's address. Web chat and phone are off without it.
    url: Option<String>,
    /// The API key of the `hub` Open WebUI account, which setup writes. Web chat and phone are
    /// off without it.
    token: Option<SecretString>,
    /// The port the tunnel reaches.
    #[serde(default = "default_public_port")]
    pub public_port: u16,
    /// The port only the containers reach: routes with no password, and `/health`.
    #[serde(default = "default_private_port")]
    pub private_port: u16,
    /// How long a stop waits for live calls and answers to end.
    #[serde(default = "default_drain_seconds")]
    drain_seconds: u64,
}

fn default_public_port() -> u16 {
    8800
}

fn default_private_port() -> u16 {
    8801
}

fn default_drain_seconds() -> u64 {
    50
}

impl HubSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_HUB_")
    }

    pub fn drain(&self) -> Duration {
        Duration::from_secs(self.drain_seconds)
    }

    /// The one client web chat and phone ask Open WebUI with, as the `hub` account.
    pub fn open_webui(&self) -> Result<OpenWebUiClient, SettingsError> {
        let url = self.url.as_deref().ok_or_else(|| SettingsError::Missing {
            name: "OPENWEBUI_HUB_URL".into(),
        })?;
        let url = Url::parse(url).map_err(|error| SettingsError::Invalid {
            name: "OPENWEBUI_HUB_URL".into(),
            reason: error.to_string(),
        })?;
        let token = self.token.clone().ok_or_else(|| SettingsError::Missing {
            name: "OPENWEBUI_HUB_TOKEN".into(),
        })?;
        Ok(OpenWebUiClient::new(url, token))
    }
}

#[cfg(test)]
mod tests;
