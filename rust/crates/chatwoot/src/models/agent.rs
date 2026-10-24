use serde::Deserialize;

use super::AccountRole;

/// A member of the account, as the account lists them.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Agent {
    pub id: u64,
    pub name: Option<String>,
    pub available_name: Option<String>,
    pub email: Option<String>,
    pub role: Option<AccountRole>,
}
