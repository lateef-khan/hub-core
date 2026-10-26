use goto::GoToCredentials;
use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

/// The shared GoTo settings. They are needed only in transfer mode `goto`.
#[derive(Debug, Clone, Deserialize)]
pub struct GoToSettings {
    /// The OAuth client's id. The client needs the Personal Access Token grant.
    pub client_id: String,
    pub client_secret: SecretString,
    /// The Personal Access Token, swapped for a one-hour access token.
    pub pat: SecretString,
    /// The GoTo account, to list its extensions.
    pub account_key: Option<String>,
}

impl GoToSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("GOTO_")
    }

    pub fn credentials(self) -> GoToCredentials {
        GoToCredentials {
            client_id: self.client_id,
            client_secret: self.client_secret,
            pat: self.pat,
            account_key: self.account_key,
        }
    }
}
