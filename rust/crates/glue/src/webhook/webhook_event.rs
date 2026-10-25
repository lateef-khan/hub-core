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
    /// Reads a webhook body. A body that is not an event this program knows, such as one with no
    /// `event`, is `Other`.
    pub fn read(body: &[u8]) -> Self {
        serde_json::from_slice(body).unwrap_or(Self::Other)
    }

    /// The job this event is, when it is a visitor writing in the Web chat inbox in a
    /// conversation the bot still holds.
    ///
    /// The one agent bot is also in the inboxes of the phone calls and of staff chat, whose
    /// incoming messages are not visitors. Chatwoot also sends a bot the messages written after
    /// a person took the conversation over; only a `pending` conversation is the bot's.
    pub fn visitor_message(&self, website_inbox: u64) -> Option<Job> {
        let Self::MessageCreated(message) = self else {
            return None;
        };
        if message.inbox_id() != Some(website_inbox)
            || message.message_type != Some(MessageType::Incoming)
        {
            return None;
        }
        let conversation = message
            .conversation
            .as_ref()
            .filter(|conversation| conversation.status == Some(ConversationStatus::Pending))?;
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

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::WebhookEvent;
    use crate::conversation::Job;

    const CHAT_INBOX: u64 = 1;
    const PHONE_INBOX: u64 = 2;
    const WEBSITE_INBOX: u64 = 3;

    /// A `message_created` webhook in the shape of Chatwoot's message webhook data: the inbox
    /// as `inbox.id` and again as the conversation's `inbox_id`.
    fn visitor_event(inbox: u64) -> Value {
        json!({
            "event": "message_created",
            "id": 101,
            "content": "Do you have a console for the X100?",
            "content_type": "text",
            "message_type": "incoming",
            "private": false,
            "source_id": null,
            "account": { "id": 7, "name": "Example" },
            "inbox": { "id": inbox, "name": "An inbox" },
            "conversation": { "id": 24, "inbox_id": inbox, "status": "pending" },
            "sender": { "id": 20, "name": "Probe Visitor", "type": "contact" },
        })
    }

    fn job_of(event: &Value) -> Option<Job> {
        WebhookEvent::read(event.to_string().as_bytes()).visitor_message(WEBSITE_INBOX)
    }

    fn visitor_job() -> Job {
        Job {
            conversation: 24,
            message: 101,
            question: "Do you have a console for the X100?".to_owned(),
        }
    }

    #[test]
    fn a_visitor_in_the_web_chat_inbox_is_answered() {
        assert_eq!(job_of(&visitor_event(WEBSITE_INBOX)), Some(visitor_job()));
    }

    #[test]
    fn the_phone_and_staff_chat_inboxes_are_not_answered() {
        assert_eq!(job_of(&visitor_event(PHONE_INBOX)), None);
        assert_eq!(job_of(&visitor_event(CHAT_INBOX)), None);
    }

    #[test]
    fn the_inbox_is_also_read_from_the_conversation() {
        let mut event = visitor_event(WEBSITE_INBOX);
        event.as_object_mut().unwrap().remove("inbox");

        assert_eq!(job_of(&event), Some(visitor_job()));
    }

    #[test]
    fn a_field_in_an_odd_shape_does_not_hide_the_rest_of_the_message() {
        let mut event = visitor_event(WEBSITE_INBOX);
        event["inbox"]["id"] = Value::Null;
        event["conversation"]["inbox_id"] = json!(WEBSITE_INBOX.to_string());

        let WebhookEvent::MessageCreated(message) =
            WebhookEvent::read(event.to_string().as_bytes())
        else {
            panic!("the message was not read");
        };
        assert_eq!(message.id, Some(101));
        assert_eq!(message.inbox_id(), None);
    }

    #[test]
    fn a_body_with_no_event_is_read_as_other() {
        let mut event = visitor_event(WEBSITE_INBOX);
        event.as_object_mut().unwrap().remove("event");

        assert_eq!(
            WebhookEvent::read(event.to_string().as_bytes()),
            WebhookEvent::Other
        );
    }
}
