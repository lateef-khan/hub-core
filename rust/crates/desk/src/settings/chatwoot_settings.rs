use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: lists the members and puts users in inboxes.
    pub admin_token: SecretString,
    /// The Platform App's token: makes users, puts them in the account, makes sign-in links.
    pub platform_token: SecretString,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
