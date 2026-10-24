use serde::Serialize;

use crate::Secret;

/// A user to create. When the email already has a user, Chatwoot answers with that user and
/// keeps its password.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NewUser {
    pub name: String,
    pub email: String,
    pub password: Secret,
}
