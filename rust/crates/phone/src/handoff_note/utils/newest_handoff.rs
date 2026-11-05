use chatwoot::models::{Message, MessageType};

/// What every handoff note starts with, which the note is found by. Both the phone and the web
/// chat write their notes under it.
const HANDOFF_HEADING: &str = "Handoff";

/// The newest handoff note on a page of messages, as written. Only a private note counts: words a
/// visitor typed are no staff note.
pub fn newest_handoff(messages: &[Message]) -> Option<&str> {
    messages
        .iter()
        .filter(|message| message.private && message.message_type != MessageType::Incoming)
        .filter_map(|message| Some((message.id, message.content.as_deref()?)))
        .filter(|(_, content)| content.starts_with(HANDOFF_HEADING))
        .max_by_key(|(id, _)| *id)
        .map(|(_, content)| content)
}
