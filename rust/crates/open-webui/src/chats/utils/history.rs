//! Open WebUI keeps a chat as a tree of messages: each has a `parentId` and `childrenIds`, and
//! `history.currentId` names the last one. A model's history is rebuilt from that tree, tool
//! results included, when a request names the saved chat.

use serde_json::{Map, Value, json};

use crate::Error;
use crate::models::SeedMessage;

/// The chat object for a new chat that starts with `seed`, oldest message first.
pub(crate) fn new_chat(title: &str, seed: &[SeedMessage], now: u64) -> Value {
    let mut messages = Map::new();
    let mut parent: Option<String> = None;
    for (offset, past) in seed.iter().enumerate() {
        let id = new_id();
        let mut message = json!({
            "id": id,
            "role": past.role.as_str(),
            "content": past.content,
            "childrenIds": [],
            "timestamp": now.saturating_sub(1000) + offset as u64,
        });
        if let Some(parent) = &parent {
            message["parentId"] = json!(parent);
            if let Some(Value::Array(children)) = messages
                .get_mut(parent)
                .and_then(|parent| parent.get_mut("childrenIds"))
            {
                children.push(json!(id));
            }
        }
        messages.insert(id.clone(), message);
        parent = Some(id);
    }
    json!({
        "title": title,
        "models": [],
        "history": { "currentId": parent, "messages": messages },
    })
}

/// One question and its empty reply, as added to a chat.
pub(crate) struct Turn<'a> {
    pub model: &'a str,
    pub question: &'a str,
    pub user_id: &'a str,
    pub reply_id: &'a str,
    pub at: u64,
}

/// Adds the question and an empty reply to the end of the chat. Returns the user message, which
/// the completion request carries.
pub(crate) fn append_turn(chat: &mut Value, turn: &Turn) -> Result<Value, Error> {
    let unexpected = |what: &str| Error::Unexpected(format!("the chat has no {what}"));
    let last = chat["history"]["currentId"].as_str().map(str::to_owned);
    let messages = chat["history"]["messages"]
        .as_object_mut()
        .ok_or_else(|| unexpected("messages"))?;

    let mut user = json!({
        "id": turn.user_id,
        "role": "user",
        "content": turn.question,
        "timestamp": turn.at,
        "models": [turn.model],
        "childrenIds": [turn.reply_id],
    });
    let reply = json!({
        "id": turn.reply_id,
        "role": "assistant",
        "content": "",
        "parentId": turn.user_id,
        "childrenIds": [],
        "model": turn.model,
        "modelName": turn.model,
        "modelIdx": 0,
        "done": false,
        "timestamp": turn.at + 1,
    });

    if let Some(last) = &last {
        let parent = messages
            .get_mut(last)
            .ok_or_else(|| unexpected("current message"))?;
        user["parentId"] = json!(last);
        match parent["childrenIds"].as_array_mut() {
            Some(children) => children.push(json!(turn.user_id)),
            None => parent["childrenIds"] = json!([turn.user_id]),
        }
    }
    // Seeded replies have no model of their own; Open WebUI shows them under this one.
    for message in messages.values_mut() {
        if message["role"] == "assistant" && message.get("model").is_none() {
            message["model"] = json!(turn.model);
            message["done"] = json!(true);
        }
    }
    messages.insert(turn.user_id.to_owned(), user.clone());
    messages.insert(turn.reply_id.to_owned(), reply);
    chat["history"]["currentId"] = json!(turn.reply_id);
    chat["models"] = json!([turn.model]);
    Ok(user)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    // The saved-chat shape recorded in the experiment: one finished turn, then a follow-up.
    fn chat_after_one_turn() -> Value {
        json!({
            "title": "chatwoot:2",
            "models": ["guest"],
            "history": {
                "currentId": "reply-1",
                "messages": {
                    "user-1": {"id": "user-1", "role": "user", "content": "Do you have a console for the X100?",
                               "childrenIds": ["reply-1"]},
                    "reply-1": {"id": "reply-1", "role": "assistant", "content": "What year is it?",
                                "parentId": "user-1", "childrenIds": [], "model": "guest", "done": true}
                }
            }
        })
    }

    #[test]
    fn a_follow_up_hangs_under_the_last_message_and_becomes_current() {
        let mut chat = chat_after_one_turn();

        let user = append_turn(
            &mut chat,
            &Turn {
                model: "guest",
                question: "It's a 2021.",
                user_id: "user-2",
                reply_id: "reply-2",
                at: 1_792_809_964,
            },
        )
        .unwrap();

        assert_eq!(user["parentId"], "reply-1");
        assert_eq!(
            chat["history"]["messages"]["reply-1"]["childrenIds"],
            json!(["user-2"])
        );
        assert_eq!(
            chat["history"]["messages"]["user-2"]["childrenIds"],
            json!(["reply-2"])
        );
        assert_eq!(chat["history"]["messages"]["reply-2"]["parentId"], "user-2");
        assert_eq!(chat["history"]["currentId"], "reply-2");
    }

    #[test]
    fn a_seeded_chat_is_a_chain_ending_at_the_last_seed_message() {
        let seed = [
            SeedMessage::user("Hi"),
            SeedMessage::assistant("Hello, how can I help?"),
        ];

        let mut chat = new_chat("chatwoot:7", &seed, 1_792_810_000);
        let messages = chat["history"]["messages"].as_object().unwrap().clone();
        let second = messages
            .values()
            .find(|m| m["role"] == "assistant")
            .unwrap();
        let first = messages.values().find(|m| m["role"] == "user").unwrap();

        assert_eq!(second["parentId"], first["id"]);
        assert_eq!(first["childrenIds"], json!([second["id"]]));
        assert_eq!(chat["history"]["currentId"], second["id"]);

        append_turn(
            &mut chat,
            &Turn {
                model: "guest",
                question: "A console for the X100?",
                user_id: "u",
                reply_id: "r",
                at: 1_792_810_100,
            },
        )
        .unwrap();
        assert_eq!(chat["history"]["messages"]["u"]["parentId"], second["id"]);
    }
}
