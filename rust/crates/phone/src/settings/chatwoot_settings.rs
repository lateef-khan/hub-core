use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: finds and makes the caller's contact and conversation and lists
    /// the teams.
    pub admin_token: SecretString,
    /// The agent bot's token: posts the lines and notes, sets the team and opens the conversation.
    /// Chatwoot shows the owner of the token as the sender, and runs its bot handoff only when a
    /// bot opens the conversation.
    pub bot_token: SecretString,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
