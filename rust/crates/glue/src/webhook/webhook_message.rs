use chatwoot::models::MessageType;
use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::{WebhookConversation, WebhookInbox};

/// The part of a `message_created` event the program reads. Every field is optional, and one in
/// a shape the program does not know is read as missing, so such an event is ignored instead of
/// refused.
#[serde_as]
#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
pub struct WebhookMessage {
    /// The message id.
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub id: Option<u64>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub message_type: Option<MessageType>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub content: Option<String>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub conversation: Option<WebhookConversation>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub inbox: Option<WebhookInbox>,
}

impl WebhookMessage {
    /// Chatwoot names the inbox twice, as `inbox.id` and as the conversation's `inbox_id`.
    pub fn inbox_id(&self) -> Option<u64> {
        self.inbox
            .as_ref()
            .and_then(|inbox| inbox.id)
            .or_else(|| self.conversation.as_ref()?.inbox_id)
    }
}
