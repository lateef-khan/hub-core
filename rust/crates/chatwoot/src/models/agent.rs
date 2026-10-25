use std::collections::BTreeMap;

use serde::Deserialize;

use super::{AccountRole, AttributeValue};

/// A member of the account, as the account lists them.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Agent {
    pub id: u64,
    pub name: Option<String>,
    pub available_name: Option<String>,
    pub email: Option<String>,
    pub role: Option<AccountRole>,
    /// Set through the Platform API; Chatwoot leaves it out when there are none.
    pub custom_attributes: Option<BTreeMap<String, AttributeValue>>,
}
