use std::collections::BTreeMap;

use serde::Serialize;

use super::MessageType;

/// A message or a private note to post.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NewMessage {
    pub content: String,
    pub message_type: MessageType,
    /// A private note, seen by staff only.
    pub private: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source_id: Option<String>,
    /// Hidden text pairs that Chatwoot keeps with the message, apart from its content, and gives
    /// back when the message is read.
    #[serde(skip_serializing_if = "BTreeMap::is_empty")]
    pub content_attributes: BTreeMap<String, String>,
}
