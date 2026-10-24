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
}
