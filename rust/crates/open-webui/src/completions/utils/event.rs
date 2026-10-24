//! What Open WebUI sends on the socket while a model answers. Each `events` message holds
//! `{chat_id, message_id, data: {type, data}}`.

use serde_json::Value;

/// The end of an answer: `chat:completion` with `done: true`.
#[derive(Debug, Clone, PartialEq)]
pub(crate) struct Done {
    pub content: Option<String>,
    /// The model's output items, in the Responses API shape.
    pub output: Vec<Value>,
    pub error: Option<Value>,
}

#[derive(Debug, PartialEq)]
pub(crate) enum ChatEvent {
    /// A tool call began: a `response:completion` event whose item is a function call.
    ToolStarted {
        item_id: String,
        name: String,
    },
    Done(Done),
    /// Anything else: streamed text, titles, other chats' messages.
    Ignored,
}

/// Reads one `events` payload as far as it concerns the reply `message_id`.
pub(crate) fn parse(payload: &Value, message_id: &str) -> ChatEvent {
    if payload["message_id"] != message_id {
        return ChatEvent::Ignored;
    }
    let data = &payload["data"];
    let inner = &data["data"];
    match data["type"].as_str() {
        Some("response:completion") => {
            let item = &inner["item"];
            if inner["type"] != "response.output_item.added" || item["type"] != "function_call" {
                return ChatEvent::Ignored;
            }
            let id = item["id"].as_str().or_else(|| item["call_id"].as_str());
            match (id, item["name"].as_str()) {
                (Some(id), Some(name)) => ChatEvent::ToolStarted {
                    item_id: id.to_owned(),
                    name: name.to_owned(),
                },
                _ => ChatEvent::Ignored,
            }
        }
        Some("chat:completion") if inner["done"] == true => ChatEvent::Done(Done {
            content: inner["content"].as_str().map(str::to_owned),
            output: inner["output"].as_array().cloned().unwrap_or_default(),
            error: Some(inner["error"].clone()).filter(|error| !error.is_null()),
        }),
        _ => ChatEvent::Ignored,
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    // Item and call ids are the ones the experiment's guest run recorded for `dab_find_model`.
    fn function_call_added(message_id: &str) -> Value {
        json!({
            "chat_id": "chat-1",
            "message_id": message_id,
            "data": {"type": "response:completion", "data": {
                "type": "response.output_item.added",
                "sequence_number": 4,
                "output_index": 0,
                "item": {"id": "fc_0eb28c04db5be8f3006adc1beda83487d195b994359a4cba18",
                         "type": "function_call", "status": "in_progress",
                         "name": "dab_find_model", "call_id": "call_oNU1MUOXo6XbWZ7kSA6KckOX",
                         "arguments": ""}
            }}
        })
    }

    #[test]
    fn a_function_call_item_is_a_tool_start() {
        assert_eq!(
            parse(&function_call_added("reply-1"), "reply-1"),
            ChatEvent::ToolStarted {
                item_id: "fc_0eb28c04db5be8f3006adc1beda83487d195b994359a4cba18".into(),
                name: "dab_find_model".into(),
            }
        );
    }

    #[test]
    fn an_event_for_another_message_is_ignored() {
        assert_eq!(
            parse(&function_call_added("reply-1"), "reply-2"),
            ChatEvent::Ignored
        );
    }

    #[test]
    fn a_reasoning_item_is_not_a_tool_start() {
        let mut event = function_call_added("reply-1");
        event["data"]["data"]["item"] = json!({"id": "rs_09a3ec5e", "type": "reasoning"});
        assert_eq!(parse(&event, "reply-1"), ChatEvent::Ignored);
    }

    #[test]
    fn streamed_text_is_ignored_and_done_is_read() {
        let streaming = json!({"chat_id": "chat-1", "message_id": "reply-1",
            "data": {"type": "chat:completion", "data": {"content": "Yes. The 2021"}}});
        let done = json!({"chat_id": "chat-1", "message_id": "reply-1",
            "data": {"type": "chat:completion", "data": {
                "done": true, "content": "Yes.", "output": [{"type": "message"}]}}});

        assert_eq!(parse(&streaming, "reply-1"), ChatEvent::Ignored);
        assert_eq!(
            parse(&done, "reply-1"),
            ChatEvent::Done(Done {
                content: Some("Yes.".into()),
                output: vec![json!({"type": "message"})],
                error: None,
            })
        );
    }
}
