//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_KB_CONFIG`, `OPENWEBUI_KB_TOKEN` and `OPENWEBUI_KB_ALLOWED_HOSTS` belong to this
//! feature. `QDRANT_API_KEY` and `OPENAI_API_KEY`
//! are shared names.

mod keys;

use std::path::PathBuf;

use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

pub use keys::Keys;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// The knowledge base YAML file.
    pub config: PathBuf,
    /// When set, a caller must send it as a bearer token.
    pub token: Option<SecretString>,
    /// Host names the server answers to, separated by commas. The server only answers to
    /// loopback names until this is set, so a program in another container needs the name it
    /// reaches the hub by here (`hub-agents:8801`).
    pub allowed_hosts: Option<String>,
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_KB_")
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
