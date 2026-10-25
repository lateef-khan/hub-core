//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_GLUE_*` belong to this program. `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`,
//! `CHATWOOT_ADMIN_TOKEN` and `CHATWOOT_BOT_TOKEN` are shared names.

mod blank_as_none;
mod chatwoot_settings;

use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

pub use chatwoot_settings::ChatwootSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// Open WebUI's address.
    pub url: Url,
    /// The API key of the Open WebUI account the program asks as.
    pub token: SecretString,
    /// The Open WebUI model that answers visitors.
    pub model: String,
    /// The Chatwoot Web chat inbox. The agent bot is in other inboxes too, and their events are
    /// not visitors.
    pub website_inbox: u64,
    /// The Chatwoot inbox whose working hours are the office hours. Without it the office is
    /// always open.
    #[serde(default, deserialize_with = "blank_as_none::blank_as_none")]
    pub hours_inbox: Option<u64>,
    /// A chat idle for longer than this is deleted by the sweep.
    #[serde(default = "default_chat_idle_minutes")]
    pub chat_idle_minutes: u64,
    /// How long one answer may take before the visitor is told it failed.
    #[serde(default = "default_answer_wait_seconds")]
    pub answer_wait_seconds: u64,
    #[serde(default = "default_port")]
    pub port: u16,
}

fn default_chat_idle_minutes() -> u64 {
    60
}

fn default_answer_wait_seconds() -> u64 {
    120
}

fn default_port() -> u16 {
    8787
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_GLUE_")
    }
}

#[cfg(test)]
mod tests;
