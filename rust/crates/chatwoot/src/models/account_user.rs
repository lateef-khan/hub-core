use serde::Deserialize;

use super::AccountRole;

/// A user's membership of an account.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct AccountUser {
    pub id: u64,
    pub account_id: u64,
    pub user_id: u64,
    pub role: AccountRole,
}
