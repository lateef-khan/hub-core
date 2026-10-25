use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

use super::{MessageSender, MessageType};

#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Message {
    pub id: u64,
    pub content: Option<String>,
    pub message_type: MessageType,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub private: bool,
    pub source_id: Option<String>,
    pub conversation_id: u64,
    pub inbox_id: Option<u64>,
    /// Unix seconds.
    pub created_at: i64,
    pub sender: Option<MessageSender>,
}
