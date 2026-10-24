use serde::Serialize;

use super::ConversationStatus;

/// A conversation to create. `source_id` is the contact's key in the inbox, from
/// [`ContactInbox`](super::ContactInbox).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NewConversation {
    pub source_id: String,
    pub inbox_id: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub contact_id: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub status: Option<ConversationStatus>,
}
