use hub_settings::SettingsError;
use open_webui::Secret;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: finds and makes the caller's contact and conversation, posts
    /// the lines, lists the teams and opens the conversation.
    pub admin_token: Secret,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
