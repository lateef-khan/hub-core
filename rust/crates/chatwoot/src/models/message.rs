use std::collections::BTreeMap;

use serde::Deserialize;
use serde_with::{DefaultOnError, DefaultOnNull, serde_as};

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
    /// The hidden pairs kept with the message. A value that is not text is read as empty text, and
    /// anything that is not an object as no pairs.
    #[serde_as(as = "DefaultOnError<BTreeMap<_, DefaultOnError>>")]
    #[serde(default)]
    pub content_attributes: BTreeMap<String, String>,
}
