use chatwoot::models::ConversationStatus;
use serde::Deserialize;

/// The part of a webhook's conversation the program reads.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct WebhookConversation {
    pub id: u64,
    pub status: ConversationStatus,
}
