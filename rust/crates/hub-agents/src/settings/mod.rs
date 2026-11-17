//! What the whole program shares, read from the environment as `OPENWEBUI_HUB_*`. A feature's
//! own settings are `OPENWEBUI_<FEATURE>_*` and are read by the feature.

use std::time::Duration;

use hub_settings::SettingsError;
use open_webui::{OpenWebUiClient, Users};
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The Open WebUI account the programs ask as; setup makes it.
const HUB_ACCOUNT: &str = "hub";

#[derive(Debug, Clone, Deserialize)]
pub struct HubSettings {
    /// Open WebUI's address. The chats and phone are off without it.
    url: Option<String>,
    /// The API key of the `hub` Open WebUI account, which setup writes. The chats and phone are
    /// off without it.
    token: Option<SecretString>,
    /// The `hub` account's password, which setup writes. The socket that carries the answers
    /// signs in with it: an API key joins no room. The chats and phone are off without it.
    password: Option<SecretString>,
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

    /// The one client the chats and phone ask Open WebUI with, as the `hub` account.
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
        let password = self
            .password
            .clone()
            .ok_or_else(|| SettingsError::Missing {
                name: "OPENWEBUI_HUB_PASSWORD".into(),
            })?;
        // Each completion carries the current span, so Open WebUI's trace of an answer joins the
        // hub's trace of the call or the chat turn.
        Ok(OpenWebUiClient::new(url, token)
            .with_socket_login(Users::service_account_email(HUB_ACCOUNT), password)
            .with_trace_context(hub_settings::telemetry::traceparent))
    }
}

#[cfg(test)]
mod tests;
