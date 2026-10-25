use chatwoot::Secret;
use hub_settings::SettingsError;
use serde::Deserialize;
use url::Url;

/// The shared Chatwoot settings.
#[derive(Debug, Clone, Deserialize)]
pub struct ChatwootSettings {
    pub url: Url,
    pub account_id: u64,
    /// An administrator's token: lists the members and puts users in inboxes.
    pub admin_token: Secret,
    /// The Platform App's token: makes users, puts them in the account, makes sign-in links.
    pub platform_token: Secret,
}

impl ChatwootSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("CHATWOOT_")
    }
}
