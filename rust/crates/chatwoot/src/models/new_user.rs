use secrecy::{ExposeSecret, SecretString};
use serde::{Serialize, Serializer};

/// A user to create. When the email already has a user, Chatwoot answers with that user and
/// keeps its password.
#[derive(Debug, Clone, Serialize)]
pub struct NewUser {
    pub name: String,
    pub email: String,
    #[serde(serialize_with = "send_secret")]
    pub password: SecretString,
}

/// The one place a secret goes out: the new user's password in the request body.
fn send_secret<S: Serializer>(secret: &SecretString, serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(secret.expose_secret())
}
