//! Open WebUI keeps a chat as a tree of messages: each has a `parentId` and `childrenIds`, and
//! `history.currentId` names the last one. A model's history is rebuilt from that tree, tool
//! results included, when a request names the saved chat.

use std::collections::BTreeMap;

use crate::Error;
use crate::chats::{Chat, ChatHistory, ChatMessage};
use crate::models::{Parent, SeedMessage};

/// The chat object for a new chat that starts with `seed`, oldest message first.
pub(crate) fn new_chat(title: &str, seed: &[SeedMessage], now: u64) -> Chat {
    let mut messages: BTreeMap<String, ChatMessage> = BTreeMap::new();
    let mut parent: Option<String> = None;
    for (offset, past) in seed.iter().enumerate() {
        let id = new_id();
        if let Some(parent) = parent.as_ref().and_then(|parent| messages.get_mut(parent)) {
            parent.children_ids.push(id.clone());
        }
        let message = ChatMessage {
            id: id.clone(),
            parent_id: parent.clone(),
            role: past.role.as_str().to_owned(),
            content: past.content.clone(),
            timestamp: Some(now.saturating_sub(1000) + offset as u64),
            ..ChatMessage::default()
        };
        messages.insert(id.clone(), message);
        parent = Some(id);
    }
    Chat {
        title: Some(title.to_owned()),
        models: Vec::new(),
        history: ChatHistory {
            current_id: parent,
            messages,
            ..ChatHistory::default()
        },
        extra: serde_json::Map::new(),
    }
}

/// One question and its empty reply, as added to a chat.
pub(crate) struct Turn<'a> {
    pub parent: Parent<'a>,
    pub model: &'a str,
    pub question: &'a str,
    pub user_id: &'a str,
    pub reply_id: &'a str,
    pub at: u64,
}

/// Adds the question under the turn's parent, and an empty reply under the question. Returns the
/// user message, which the completion request carries.
pub(crate) fn append_turn(chat: &mut Chat, turn: &Turn) -> Result<ChatMessage, Error> {
    let history = &mut chat.history;
    let last = match turn.parent {
        Parent::Current => history.current_id.clone(),
        Parent::Message(id) => Some(id.to_owned()),
        Parent::Root => None,
    };
    if let Some(last) = &last {
        history
            .messages
            .get_mut(last)
            .ok_or_else(|| Error::Unexpected(format!("the chat has no message {last}")))?
            .children_ids
            .push(turn.user_id.to_owned());
    }

    let user = ChatMessage {
        id: turn.user_id.to_owned(),
        parent_id: last,
        children_ids: vec![turn.reply_id.to_owned()],
        role: "user".into(),
        content: turn.question.to_owned(),
        models: Some(vec![turn.model.to_owned()]),
        timestamp: Some(turn.at),
        ..ChatMessage::default()
    };
    let reply = ChatMessage {
        id: turn.reply_id.to_owned(),
        parent_id: Some(turn.user_id.to_owned()),
        role: "assistant".into(),
        model: Some(turn.model.to_owned()),
        model_name: Some(turn.model.to_owned()),
        model_idx: Some(0),
        done: Some(false),
        timestamp: Some(turn.at + 1),
        ..ChatMessage::default()
    };

    // Seeded replies have no model of their own; Open WebUI shows them under this one.
    for message in history.messages.values_mut() {
        if message.role == "assistant" && message.model.is_none() {
            message.model = Some(turn.model.to_owned());
            message.done = Some(true);
        }
    }
    history
        .messages
        .insert(turn.user_id.to_owned(), user.clone());
    history.messages.insert(turn.reply_id.to_owned(), reply);
    history.current_id = Some(turn.reply_id.to_owned());
    chat.models = vec![turn.model.to_owned()];
    Ok(user)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}

#[cfg(test)]
mod tests {
    use serde::Deserialize;
    use serde_json::{Value, json};

    use super::*;

    #[derive(Deserialize)]
    struct Record {
        chat: Chat,
    }

    // A saved chat with one finished turn, then a follow-up.
    fn chat_after_one_turn() -> Chat {
        let record: Record = serde_json::from_str(include_str!(
            "../../../tests/fixtures/chat_after_one_turn.json"
        ))
        .unwrap();
        record.chat
    }

    fn follow_up(chat: &mut Chat) -> ChatMessage {
        append_turn(
            chat,
            &Turn {
                parent: Parent::Current,
                model: "guest",
                question: "It's a 2021.",
                user_id: "user-2",
                reply_id: "reply-2",
                at: 1_792_809_964,
            },
        )
        .unwrap()
    }

    #[test]
    fn a_follow_up_hangs_under_the_last_message_and_becomes_current() {
        let mut chat = chat_after_one_turn();

        let user = follow_up(&mut chat);

        let messages = &chat.history.messages;
        assert_eq!(user.parent_id.as_deref(), Some("reply-1"));
        assert_eq!(messages["reply-1"].children_ids, ["user-2"]);
        assert_eq!(messages["user-2"].children_ids, ["reply-2"]);
        assert_eq!(messages["reply-2"].parent_id.as_deref(), Some("user-2"));
        assert_eq!(chat.history.current_id.as_deref(), Some("reply-2"));
    }

    // Open WebUI keeps more on a chat than the tree; a chat written back keeps all of it.
    #[test]
    fn fields_open_webui_keeps_survive_a_follow_up() {
        let mut record: Value = serde_json::from_str(include_str!(
            "../../../tests/fixtures/chat_after_one_turn.json"
        ))
        .unwrap();
        record["chat"]["params"] = json!({"temperature": 0.2});
        record["chat"]["history"]["messages"]["reply-1"]["usage"] = json!({"total_tokens": 40531});
        let mut chat: Chat = serde_json::from_value(record["chat"].clone()).unwrap();

        follow_up(&mut chat);

        let written = serde_json::to_value(&chat).unwrap();
        assert_eq!(written["params"], json!({"temperature": 0.2}));
        assert_eq!(
            written["history"]["messages"]["reply-1"]["usage"],
            json!({"total_tokens": 40531})
        );
        assert_eq!(
            written["history"]["messages"]["reply-1"]["content"],
            record["chat"]["history"]["messages"]["reply-1"]["content"]
        );
    }

    // A null where a text or list belongs, or an odd id in a list, must not stop the chat from loading.
    #[test]
    fn a_chat_with_null_fields_loads_and_takes_a_follow_up() {
        let mut record: Value = serde_json::from_str(include_str!(
            "../../../tests/fixtures/chat_after_one_turn.json"
        ))
        .unwrap();
        let chat = &mut record["chat"];
        chat["models"] = Value::Null;
        chat["history"]["messages"]["reply-1"]["content"] = Value::Null;
        chat["history"]["messages"]["user-1"]["models"] = json!(["guest", null]);
        chat["history"]["messages"]["user-1"]["childrenIds"] = json!(["reply-1", 7]);
        chat["history"]["messages"]["reply-1"]["childrenIds"] = Value::Null;
        let mut chat: Chat = serde_json::from_value(record["chat"].clone()).unwrap();

        let messages = &chat.history.messages;
        assert_eq!(messages["reply-1"].content, "");
        assert_eq!(
            messages["user-1"].models.as_deref(),
            Some(&["guest".to_owned()][..])
        );
        assert_eq!(messages["user-1"].children_ids, ["reply-1"]);

        follow_up(&mut chat);
        assert_eq!(chat.history.messages["reply-1"].children_ids, ["user-2"]);
        assert_eq!(chat.models, ["guest"]);
    }

    fn question(chat: &mut Chat, parent: Parent, user_id: &str, reply_id: &str) -> ChatMessage {
        append_turn(
            chat,
            &Turn {
                parent,
                model: "guest",
                question: "Is the x80-console in stock?",
                user_id,
                reply_id,
                at: 1_792_809_964,
            },
        )
        .unwrap()
    }

    // Open WebUI rebuilds the model's messages by following `parentId` up from the question, so a
    // question placed under a finished reply never sees a reply that is still being written.
    #[test]
    fn a_question_under_a_named_message_skips_the_current_one() {
        let mut chat = chat_after_one_turn();
        question(&mut chat, Parent::Current, "warm-up", "warm-up-reply");

        let user = question(&mut chat, Parent::Message("reply-1"), "user-2", "reply-2");

        let messages = &chat.history.messages;
        assert_eq!(user.parent_id.as_deref(), Some("reply-1"));
        assert_eq!(messages["reply-1"].children_ids, ["warm-up", "user-2"]);
        assert!(messages["warm-up-reply"].children_ids.is_empty());
        assert_eq!(chat.history.current_id.as_deref(), Some("reply-2"));
    }

    #[test]
    fn a_question_at_the_root_has_no_parent_and_becomes_current() {
        let mut chat = new_chat("call:k1", &[], 1_792_810_000);
        question(&mut chat, Parent::Root, "warm-up", "warm-up-reply");

        let user = question(&mut chat, Parent::Root, "user-1", "reply-1");

        assert_eq!(user.parent_id, None);
        assert!(
            chat.history.messages["warm-up-reply"]
                .children_ids
                .is_empty()
        );
        assert_eq!(chat.history.current_id.as_deref(), Some("reply-1"));
    }

    #[test]
    fn a_question_under_a_message_the_chat_does_not_have_fails() {
        let mut chat = chat_after_one_turn();

        let result = append_turn(
            &mut chat,
            &Turn {
                parent: Parent::Message("gone"),
                model: "guest",
                question: "Is the x80-console in stock?",
                user_id: "user-2",
                reply_id: "reply-2",
                at: 1_792_809_964,
            },
        );

        assert!(matches!(result, Err(Error::Unexpected(_))));
    }

    #[test]
    fn a_seeded_chat_is_a_chain_ending_at_the_last_seed_message() {
        let seed = [
            SeedMessage::user("Hi"),
            SeedMessage::assistant("Hello, how can I help?"),
        ];

        let mut chat = new_chat("chatwoot:7", &seed, 1_792_810_000);
        let messages = chat.history.messages.clone();
        let second = messages.values().find(|m| m.role == "assistant").unwrap();
        let first = messages.values().find(|m| m.role == "user").unwrap();

        assert_eq!(second.parent_id.as_ref(), Some(&first.id));
        assert_eq!(first.children_ids, std::slice::from_ref(&second.id));
        assert_eq!(chat.history.current_id.as_ref(), Some(&second.id));

        append_turn(
            &mut chat,
            &Turn {
                parent: Parent::Current,
                model: "guest",
                question: "A console for the X100?",
                user_id: "u",
                reply_id: "r",
                at: 1_792_810_100,
            },
        )
        .unwrap();
        assert_eq!(
            chat.history.messages["u"].parent_id.as_ref(),
            Some(&second.id)
        );
    }
}
