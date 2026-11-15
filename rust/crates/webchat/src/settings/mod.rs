//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_WEBCHAT_*` belong to this feature. `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`,
//! `CHATWOOT_ADMIN_TOKEN` and `CHATWOOT_BOT_TOKEN` are shared names.

mod blank_as_none;
mod chatwoot_settings;

use hub_settings::SettingsError;
use serde::Deserialize;

pub use chatwoot_settings::ChatwootSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// The Open WebUI model that answers visitors.
    pub model: String,
    /// The Chatwoot Web chat inbox. The agent bot is in other inboxes too, and their events are
    /// not visitors.
    pub website_inbox: u64,
    /// The Chatwoot inbox whose working hours are the office hours. Without it the
    /// `business_hours` tool tells the model to use the clock tool.
    #[serde(default, deserialize_with = "blank_as_none::blank_as_none")]
    pub hours_inbox: Option<u64>,
    /// A chat idle for longer than this is deleted by the sweep.
    #[serde(default = "default_chat_idle_minutes")]
    pub chat_idle_minutes: u64,
    /// How long one answer may take before the visitor is told it failed.
    #[serde(default = "default_answer_wait_seconds")]
    pub answer_wait_seconds: u64,
}

fn default_chat_idle_minutes() -> u64 {
    60
}

fn default_answer_wait_seconds() -> u64 {
    120
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_WEBCHAT_")
    }
}

#[cfg(test)]
mod tests;
