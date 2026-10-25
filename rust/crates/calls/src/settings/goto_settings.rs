use goto::GoToCredentials;
use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

/// The shared GoTo settings.
#[derive(Debug, Clone, Deserialize)]
pub struct GoToSettings {
    /// The GoTo OAuth client's id. The client must have the Personal Access Token grant on.
    pub client_id: String,
    pub client_secret: SecretString,
    pub personal_access_token: SecretString,
    /// The GoTo account whose calls are copied.
    pub account_key: String,
}

impl GoToSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("GOTO_")
    }

    pub fn credentials(&self) -> GoToCredentials {
        GoToCredentials {
            client_id: self.client_id.clone(),
            client_secret: self.client_secret.clone(),
            pat: self.personal_access_token.clone(),
            account_key: Some(self.account_key.clone()),
        }
    }
}
