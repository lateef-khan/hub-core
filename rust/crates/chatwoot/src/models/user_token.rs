use serde::Deserialize;

use crate::Secret;

/// The access token of a user the Platform App made.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct UserToken {
    pub access_token: Secret,
}
