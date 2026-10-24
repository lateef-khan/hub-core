use chatwoot::models::{ConversationStatus, MessageType};
use serde::Deserialize;

use super::WebhookConversation;
use crate::conversation::Job;

/// An event from Chatwoot's agent bot webhook. Every field is optional, because the events
/// differ and most are not for this program.
#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
pub struct WebhookEvent {
    #[serde(default)]
    pub event: String,
    /// The message id on a message event.
    pub id: Option<u64>,
    pub message_type: Option<MessageType>,
    pub content: Option<String>,
    pub conversation: Option<WebhookConversation>,
}

impl WebhookEvent {
    /// The job this event is, when it is a visitor writing in a conversation the bot still holds.
    ///
    /// Chatwoot also sends a bot the messages written after a person took the conversation over;
    /// only a `pending` conversation is the bot's.
    pub fn visitor_message(&self) -> Option<Job> {
        if self.event != "message_created" || self.message_type != Some(MessageType::Incoming) {
            return None;
        }
        let conversation = self
            .conversation
            .as_ref()
            .filter(|conversation| conversation.status == ConversationStatus::Pending)?;
        let question = self
            .content
            .as_deref()
            .filter(|content| !content.trim().is_empty())?;
        Some(Job {
            conversation: conversation.id,
            message: self.id?,
            question: question.to_owned(),
        })
    }
}
