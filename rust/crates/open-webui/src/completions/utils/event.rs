//! What a socket event means for the reply being waited on.

use crate::socket::{
    ChatCompletion, EventData, KnownEvent, OutputItem, ResponseCompletion, SocketEvent,
};

#[derive(Debug, PartialEq)]
pub(crate) enum ChatEvent {
    /// A tool call began: a `response:completion` event whose item is a function call.
    ToolStarted { item_id: String, name: String },
    /// The end of an answer: `chat:completion` with `done: true`.
    Done(ChatCompletion),
    /// Anything else: streamed text, titles, other chats' messages.
    Ignored,
}

/// Reads one `events` message as far as it concerns the reply `message_id`.
pub(crate) fn parse(event: SocketEvent, message_id: &str) -> ChatEvent {
    if event.message_id.as_deref() != Some(message_id) {
        return ChatEvent::Ignored;
    }
    let EventData::Known(known) = event.data else {
        return ChatEvent::Ignored;
    };
    match known {
        KnownEvent::ResponseCompletion(ResponseCompletion::OutputItemAdded {
            item: OutputItem::FunctionCall { id, call_id, name },
        }) => match (id.or(call_id), name) {
            (Some(item_id), Some(name)) => ChatEvent::ToolStarted { item_id, name },
            _ => ChatEvent::Ignored,
        },
        KnownEvent::ChatCompletion(done) if done.is_done() => ChatEvent::Done(done),
        _ => ChatEvent::Ignored,
    }
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::*;

    fn event(value: Value) -> SocketEvent {
        serde_json::from_value(value).unwrap()
    }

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
            parse(event(function_call_added("reply-1")), "reply-1"),
            ChatEvent::ToolStarted {
                item_id: "fc_0eb28c04db5be8f3006adc1beda83487d195b994359a4cba18".into(),
                name: "dab_find_model".into(),
            }
        );
    }

    #[test]
    fn an_event_for_another_message_is_ignored() {
        assert_eq!(
            parse(event(function_call_added("reply-1")), "reply-2"),
            ChatEvent::Ignored
        );
    }

    #[test]
    fn a_reasoning_item_is_not_a_tool_start() {
        let mut added = function_call_added("reply-1");
        added["data"]["data"]["item"] = json!({"id": "rs_09a3ec5e", "type": "reasoning"});
        assert_eq!(parse(event(added), "reply-1"), ChatEvent::Ignored);
    }

    #[test]
    fn streamed_text_is_ignored_and_done_is_read() {
        let streaming = json!({"chat_id": "chat-1", "message_id": "reply-1",
            "data": {"type": "chat:completion", "data": {"content": "Yes. The 2021"}}});
        let done = json!({"chat_id": "chat-1", "message_id": "reply-1",
            "data": {"type": "chat:completion", "data": {
                "done": true, "content": "Yes.", "output": [{"type": "message"}]}}});

        assert_eq!(parse(event(streaming), "reply-1"), ChatEvent::Ignored);
        assert_eq!(
            parse(event(done), "reply-1"),
            ChatEvent::Done(ChatCompletion {
                done: Some(true),
                content: Some("Yes.".into()),
                output: Some(vec![OutputItem::Message { content: vec![] }]),
                error: None,
            })
        );
    }

    // Every message of the recorded socket logs reads as an event.
    #[test]
    fn the_recorded_socket_logs_parse() {
        for log in [
            include_str!("../../../tests/fixtures/socket_find_model_twice.json"),
            include_str!("../../../tests/fixtures/socket_no_done.json"),
            include_str!("../../../tests/fixtures/socket_transfer_no_text.json"),
            include_str!("../../../tests/fixtures/socket_x100_console.json"),
        ] {
            let events: Vec<SocketEvent> = serde_json::from_str(log).unwrap();
            assert!(
                events
                    .iter()
                    .all(|event| matches!(event.data, EventData::Known(_)))
            );
        }
    }
}
