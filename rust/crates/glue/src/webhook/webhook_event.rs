use chatwoot::models::{ConversationStatus, MessageType};
use serde::Deserialize;

use super::WebhookMessage;
use crate::conversation::Job;

/// An event from Chatwoot's agent bot webhook. Only a new message is for this program; every
/// other kind is read as `Other` and ignored.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "event", rename_all = "snake_case")]
pub enum WebhookEvent {
    MessageCreated(WebhookMessage),
    #[serde(other)]
    Other,
}

impl WebhookEvent {
    /// The job this event is, when it is a visitor writing in a conversation the bot still holds.
    ///
    /// Chatwoot also sends a bot the messages written after a person took the conversation over;
    /// only a `pending` conversation is the bot's.
    pub fn visitor_message(&self) -> Option<Job> {
        let Self::MessageCreated(message) = self else {
            return None;
        };
        if message.message_type != Some(MessageType::Incoming) {
            return None;
        }
        let conversation = message
            .conversation
            .as_ref()
            .filter(|conversation| conversation.status == ConversationStatus::Pending)?;
        let question = message
            .content
            .as_deref()
            .filter(|content| !content.trim().is_empty())?;
        Some(Job {
            conversation: conversation.id,
            message: message.id?,
            question: question.to_owned(),
        })
    }
}
