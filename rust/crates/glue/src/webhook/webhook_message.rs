use chatwoot::models::MessageType;
use serde::Deserialize;

use super::WebhookConversation;

/// The part of a `message_created` event the program reads. The fields are optional, so an
/// event without them is ignored instead of refused.
#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
pub struct WebhookMessage {
    /// The message id.
    pub id: Option<u64>,
    pub message_type: Option<MessageType>,
    pub content: Option<String>,
    pub conversation: Option<WebhookConversation>,
}
