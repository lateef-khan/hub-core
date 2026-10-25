use chatwoot::models::ConversationStatus;
use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

/// The part of a webhook's conversation the program reads. A field in a shape the program does
/// not know is read as missing, so the event is ignored instead of refused.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct WebhookConversation {
    pub id: u64,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub status: Option<ConversationStatus>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub inbox_id: Option<u64>,
}
