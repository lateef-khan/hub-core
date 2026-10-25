//! What the whole program shares, read from the environment as `OPENWEBUI_HUB_*`. A feature's
//! own settings are `OPENWEBUI_<FEATURE>_*` and are read by the feature.

use std::time::Duration;

use hub_settings::SettingsError;
use open_webui::OpenWebUiClient;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The features that can be kept off with `OPENWEBUI_HUB_OFF`.
pub const FEATURES: [&str; 5] = ["glue", "sideband", "kb", "calls", "desk"];

#[derive(Debug, Clone, Deserialize)]
pub struct HubSettings {
    /// Open WebUI's address. Web chat and phone are off without it.
    url: Option<Url>,
    /// The API key of the `hub` Open WebUI account, which setup writes. Web chat and phone are
    /// off without it.
    token: Option<SecretString>,
    /// The port the tunnel reaches.
    #[serde(default = "default_public_port")]
    pub public_port: u16,
    /// The port only the containers reach: routes with no password, and `/health`.
    #[serde(default = "default_private_port")]
    pub private_port: u16,
    /// Features to keep off, separated by commas, such as `calls,desk`.
    #[serde(default)]
    off: Option<String>,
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

    /// The names in `OPENWEBUI_HUB_OFF`, in lower case.
    pub fn off(&self) -> Vec<String> {
        self.off
            .iter()
            .flat_map(|names| names.split(','))
            .map(|name| name.trim().to_lowercase())
            .filter(|name| !name.is_empty())
            .collect()
    }

    /// Whether `OPENWEBUI_HUB_OFF` keeps this feature off.
    pub fn keeps_off(&self, feature: &str) -> bool {
        self.off().iter().any(|name| name == feature)
    }

    /// The names in `OPENWEBUI_HUB_OFF` that are no feature, which is a typo to tell the
    /// operator about.
    pub fn unknown_off(&self) -> Vec<String> {
        self.off()
            .into_iter()
            .filter(|name| !FEATURES.contains(&name.as_str()))
            .collect()
    }

    pub fn drain(&self) -> Duration {
        Duration::from_secs(self.drain_seconds)
    }

    /// The one client web chat and phone ask Open WebUI with, as the `hub` account.
    pub fn open_webui(&self) -> Result<OpenWebUiClient, SettingsError> {
        let url = self.url.clone().ok_or_else(|| SettingsError::Missing {
            name: "OPENWEBUI_HUB_URL".into(),
        })?;
        let token = self.token.clone().ok_or_else(|| SettingsError::Missing {
            name: "OPENWEBUI_HUB_TOKEN".into(),
        })?;
        Ok(OpenWebUiClient::new(url, token))
    }
}

#[cfg(test)]
mod tests;
