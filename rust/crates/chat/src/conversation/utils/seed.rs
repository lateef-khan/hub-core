use chatwoot::models::{Message, MessageType};

use crate::assistant::SeedLine;

/// What a new session knows: the visitor's messages, and ours and staff's. Private notes,
/// activity lines and empty messages are left out.
pub fn seed_from(messages: &[Message]) -> Vec<SeedLine> {
    messages
        .iter()
        .filter(|message| !message.private)
        .filter_map(|message| {
            let content = message
                .content
                .as_deref()
                .filter(|content| !content.trim().is_empty())?;
            match message.message_type {
                MessageType::Incoming => Some(SeedLine::Visitor(content.to_owned())),
                MessageType::Outgoing => Some(SeedLine::Team(content.to_owned())),
                MessageType::Activity | MessageType::Template => None,
            }
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::seed_from;
    use crate::assistant::SeedLine;

    fn messages(rows: serde_json::Value) -> Vec<chatwoot::models::Message> {
        serde_json::from_value(rows).unwrap()
    }

    fn row(id: u64, kind: u8, content: &str, private: bool) -> serde_json::Value {
        json!({
            "id": id, "content": content, "message_type": kind, "private": private,
            "conversation_id": 24, "created_at": 1_790_236_608 + id,
        })
    }

    #[test]
    fn the_visitor_and_the_team_are_kept_apart() {
        let rows = messages(json!([
            row(1, 0, "Hi, my console is dark.", false),
            row(2, 1, "Is it plugged in?", false),
            row(3, 1, "Wants a technician visit", true),
            row(4, 2, "Conversation was assigned", false),
            row(5, 0, "   ", false),
        ]));

        assert_eq!(
            seed_from(&rows),
            vec![
                SeedLine::Visitor("Hi, my console is dark.".to_owned()),
                SeedLine::Team("Is it plugged in?".to_owned()),
            ]
        );
    }
}
