//! What the voice is told about a caller's earlier handoff.

mod utils;

use chatwoot::models::{Message, MessageType};
use chatwoot::{ChatwootClient, Error};

pub use utils::brief_text::{HANDOFF_HEADING, brief_text};

/// The brief for a caller: the newest private handoff note on their conversation in the phone
/// inbox. None for a caller staff do not know, a conversation with no handoff note, and a
/// note with no summary. Only the newest page of messages is read: a call waits on this, and
/// a note older than a page is history, not the reason for this call.
pub async fn find(
    chatwoot: &ChatwootClient,
    inbox: u64,
    number: &str,
) -> Result<Option<String>, Error> {
    let Some(contact) = chatwoot
        .contacts()
        .search(number)
        .await?
        .into_iter()
        .find(|contact| contact.phone_number.as_deref() == Some(number))
    else {
        return Ok(None);
    };
    let Some(conversation) = chatwoot
        .contacts()
        .conversations(contact.id)
        .await?
        .into_iter()
        .find(|conversation| conversation.inbox_id == inbox)
    else {
        return Ok(None);
    };
    let page = chatwoot
        .conversations()
        .messages(conversation.id, None)
        .await?;
    Ok(newest_handoff(&page).and_then(brief_text))
}

/// Only a private note counts: words a visitor typed are no staff note.
fn newest_handoff(messages: &[Message]) -> Option<&str> {
    messages
        .iter()
        .filter(|message| message.private && message.message_type != MessageType::Incoming)
        .filter_map(|message| Some((message.id, message.content.as_deref()?)))
        .filter(|(_, content)| content.starts_with(HANDOFF_HEADING))
        .max_by_key(|(id, _)| *id)
        .map(|(_, content)| content)
}

#[cfg(test)]
mod tests;
