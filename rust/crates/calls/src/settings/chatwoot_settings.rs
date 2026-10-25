use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: reads, and makes the caller's contact and conversation.
    pub admin_token: SecretString,
    /// The agent bot's token: posts the notes and gives a conversation to staff.
    pub bot_token: SecretString,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
