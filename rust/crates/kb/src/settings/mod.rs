//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_KB_CONFIG`, `OPENWEBUI_KB_PORT`, `OPENWEBUI_KB_TOKEN` and
//! `OPENWEBUI_KB_ALLOWED_HOSTS` belong to this program. `QDRANT_API_KEY` and `OPENAI_API_KEY`
//! are shared names.

mod keys;

use std::path::PathBuf;

use hub_settings::SettingsError;
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;

pub use keys::Keys;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// The knowledge base YAML file.
    pub config: PathBuf,
    /// The port the MCP server listens on.
    #[serde(default = "default_port")]
    pub port: u16,
    /// When set, a caller must send it as a bearer token.
    pub token: Option<SecretString>,
    /// Host names the server answers to, separated by commas. The server only answers to
    /// loopback names until this is set, so a program in another container needs its own name
    /// here (`kb:8791`).
    pub allowed_hosts: Option<String>,
}

fn default_port() -> u16 {
    8791
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        let mut settings: Self = hub_settings::load("OPENWEBUI_KB_")?;
        // A blank value in an env file means "not set".
        settings.token = settings
            .token
            .filter(|token| !token.expose_secret().is_empty());
        settings.allowed_hosts = settings.allowed_hosts.filter(|hosts| !hosts.is_empty());
        Ok(settings)
    }

    pub fn allowed_hosts(&self) -> Vec<String> {
        self.allowed_hosts
            .iter()
            .flat_map(|hosts| hosts.split(','))
            .map(str::trim)
            .filter(|host| !host.is_empty())
            .map(str::to_owned)
            .collect()
    }
}
