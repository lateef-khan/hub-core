use goto::{GoToCredentials, Secret};
use hub_settings::SettingsError;
use serde::Deserialize;

use super::utils::as_text::as_text;

/// The shared GoTo settings.
#[derive(Debug, Clone, Deserialize)]
pub struct GoToSettings {
    /// The GoTo OAuth client's id. The client must have the Personal Access Token grant on.
    #[serde(deserialize_with = "as_text")]
    pub client_id: String,
    pub client_secret: Secret,
    pub personal_access_token: Secret,
    /// The GoTo account whose calls are copied.
    #[serde(deserialize_with = "as_text")]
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
