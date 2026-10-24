use serde::Deserialize;
use serde_json::{Map, Value};

use super::{MessageSender, MessageType};

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Message {
    pub id: u64,
    pub content: Option<String>,
    pub message_type: MessageType,
    #[serde(default)]
    pub private: bool,
    pub source_id: Option<String>,
    pub content_attributes: Option<Map<String, Value>>,
    pub conversation_id: u64,
    pub inbox_id: Option<u64>,
    /// Unix seconds.
    pub created_at: i64,
    pub sender: Option<MessageSender>,
}
