use std::collections::BTreeMap;

use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

use super::{AttributeValue, ContactInbox};

#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Contact {
    pub id: u64,
    pub name: Option<String>,
    pub email: Option<String>,
    pub phone_number: Option<String>,
    pub custom_attributes: Option<BTreeMap<String, AttributeValue>>,
    /// Empty where Chatwoot leaves it out, as inside a conversation's `meta`.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub contact_inboxes: Vec<ContactInbox>,
}
