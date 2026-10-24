use serde::Deserialize;
use serde_json::{Map, Value};

use super::ContactInbox;

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Contact {
    pub id: u64,
    pub name: Option<String>,
    pub email: Option<String>,
    pub phone_number: Option<String>,
    pub custom_attributes: Option<Map<String, Value>>,
    /// Empty where Chatwoot leaves it out, as inside a conversation's `meta`.
    #[serde(default)]
    pub contact_inboxes: Vec<ContactInbox>,
}
