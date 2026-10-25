use secrecy::SecretString;
use serde::Deserialize;

/// The access token of a user the Platform App made.
#[derive(Debug, Clone, Deserialize)]
pub struct UserToken {
    pub access_token: SecretString,
}
