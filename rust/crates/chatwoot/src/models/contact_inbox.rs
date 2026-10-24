use serde::Deserialize;

use super::Inbox;

/// A contact's place in an inbox. `source_id` is the contact's key there; creating a
/// conversation needs it.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct ContactInbox {
    pub source_id: String,
    pub inbox: Option<Inbox>,
}
