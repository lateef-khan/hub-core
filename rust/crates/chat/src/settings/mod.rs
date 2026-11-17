//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_CHAT_*` belong to this feature. `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`,
//! `CHATWOOT_ADMIN_TOKEN` and `CHATWOOT_BOT_TOKEN` are shared names, and so is
//! `OPENWEBUI_HUB_INBOX_FILE`, the inbox file that lists the chats.

mod chatwoot_settings;

use hub_settings::SettingsError;
use serde::Deserialize;

pub use chatwoot_settings::ChatwootSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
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
        hub_settings::load("OPENWEBUI_CHAT_")
    }
}

#[cfg(test)]
mod tests;
