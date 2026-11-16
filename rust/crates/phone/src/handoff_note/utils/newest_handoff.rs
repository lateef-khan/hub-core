use chatwoot::models::{Message, MessageType};

use crate::desk::{TRANSFER_NOTE_KEY, TRANSFER_NOTE_VALUE};

/// The newest transfer note on a page of messages, as written. It is found by the hidden pair
/// the program put on it, not by its words, which the model wrote. Only a private note counts:
/// words a visitor typed are no staff note.
pub fn newest_handoff(messages: &[Message]) -> Option<&str> {
    messages
        .iter()
        .filter(|message| message.private && message.message_type != MessageType::Incoming)
        .filter(|message| {
            message
                .content_attributes
                .get(TRANSFER_NOTE_KEY)
                .is_some_and(|value| value == TRANSFER_NOTE_VALUE)
        })
        .filter_map(|message| Some((message.id, message.content.as_deref()?)))
        .max_by_key(|(id, _)| *id)
        .map(|(_, content)| content)
}
