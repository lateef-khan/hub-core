use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: reads the history and the teams, and changes contacts.
    pub admin_token: SecretString,
    /// The agent bot's token: posts the answers and hands a chat to staff.
    pub bot_token: SecretString,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
