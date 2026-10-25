use std::collections::BTreeMap;

use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

use super::{AttributeValue, ConversationMeta, ConversationStatus, Message};

#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Conversation {
    /// The display id, the one every conversation call takes.
    pub id: u64,
    pub uuid: Option<String>,
    pub inbox_id: u64,
    pub status: ConversationStatus,
    pub meta: Option<ConversationMeta>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub labels: Vec<String>,
    pub custom_attributes: Option<BTreeMap<String, AttributeValue>>,
    /// Unix seconds.
    pub last_activity_at: Option<i64>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub messages: Vec<Message>,
    pub last_non_activity_message: Option<Message>,
}
