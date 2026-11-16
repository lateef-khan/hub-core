use std::collections::BTreeMap;

use chatwoot::ChatwootClient;
use chatwoot::models::{Message, MessageType, NewMessage};

use super::BlankNote;

/// The hidden Chatwoot pair (`content_attributes`) on every staff note, so a note is found by
/// this pair and not by words the model wrote.
const KEY: &str = "hub_core_note";
/// The value of [`KEY`] on a staff note.
const VALUE: &str = "transfer";

/// The private note for the person who takes a conversation over, as the model wrote it. No
/// word is added.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StaffNote(String);

impl StaffNote {
    /// The note, kept exactly as written. A note of no words is refused.
    pub fn new(text: impl Into<String>) -> Result<Self, BlankNote> {
        let text = text.into();
        if text.trim().is_empty() {
            return Err(BlankNote);
        }

        Ok(Self(text))
    }

    /// The words of the note.
    pub fn text(&self) -> &str {
        &self.0
    }

    /// The private message that carries the note and the hidden pair.
    pub fn message(&self) -> NewMessage {
        NewMessage {
            content: self.0.clone(),
            message_type: MessageType::Outgoing,
            private: true,
            source_id: None,
            content_attributes: BTreeMap::from([(KEY.to_owned(), VALUE.to_owned())]),
        }
    }

    /// Posts the note to the conversation. `client` is the bot: Chatwoot shows the owner of the
    /// token as the sender.
    pub async fn post(
        &self,
        client: &ChatwootClient,
        conversation: u64,
    ) -> Result<(), chatwoot::Error> {
        client
            .messages()
            .create(conversation, &self.message())
            .await
            .map(drop)
    }

    /// Whether a message is a staff note: a private note of ours that carries the hidden pair.
    /// Words a visitor typed are no staff note, whatever they carry.
    pub fn is_in(message: &Message) -> bool {
        message.private
            && message.message_type != MessageType::Incoming
            && message
                .content_attributes
                .get(KEY)
                .is_some_and(|value| value == VALUE)
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::StaffNote;
    use crate::BlankNote;

    #[test]
    fn a_note_of_no_words_is_refused() {
        assert_eq!(StaffNote::new(""), Err(BlankNote));
        assert_eq!(StaffNote::new(" \n\t "), Err(BlankNote));
    }

    #[test]
    fn the_message_is_a_private_outgoing_note_with_the_hidden_pair_and_the_words_as_written() {
        let note = StaffNote::new("Wants a technician visit\n- Serial SN123\n").unwrap();

        assert_eq!(
            serde_json::to_value(note.message()).unwrap(),
            json!({
                "content": "Wants a technician visit\n- Serial SN123\n",
                "message_type": "outgoing",
                "private": true,
                "content_attributes": { "hub_core_note": "transfer" },
            })
        );
    }
}
