use chatwoot::models::{Message, MessageType};
use open_webui::models::SeedMessage;

/// What a new chat starts from: the visitor's messages as `user`, and ours and staff's as
/// `assistant`. Private notes, activity lines and empty messages are left out.
pub fn seed_from(messages: &[Message]) -> Vec<SeedMessage> {
    messages
        .iter()
        .filter(|message| !message.private)
        .filter_map(|message| {
            let content = message
                .content
                .as_deref()
                .filter(|content| !content.trim().is_empty())?;
            match message.message_type {
                MessageType::Incoming => Some(SeedMessage::user(content)),
                MessageType::Outgoing => Some(SeedMessage::assistant(content)),
                MessageType::Activity | MessageType::Template => None,
            }
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use open_webui::models::SeedMessage;
    use serde_json::json;

    use super::seed_from;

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
    fn the_visitor_is_user_and_the_team_is_assistant() {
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
                SeedMessage::user("Hi, my console is dark."),
                SeedMessage::assistant("Is it plugged in?"),
            ]
        );
    }
}
