use serde::{Deserialize, Serialize};

/// What a user may do in an account.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum AccountRole {
    Agent,
    Administrator,
}
