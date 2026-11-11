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
    /// The model failed: `chat:message:error`, with the reason as Open WebUI gave it.
    Failed(String),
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
        KnownEvent::MessageError(failed) => ChatEvent::Failed(failed.error.message()),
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

    // Item and call ids are the ones a recorded guest run gave for `dab_find_model`.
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

    // The shape Open WebUI v0.13.0 `main.py` emits when the provider refuses the request: the
    // text of the provider's error, and `done: true`. On 2026-11-10 the text was this one.
    fn model_error(done: Option<bool>) -> Value {
        let mut data =
            json!({"error": {"content": "Token rate limit exceeded, please try again later."}});
        if let Some(done) = done {
            data["done"] = done.into();
        }
        json!({"chat_id": "chat-1", "message_id": "reply-1",
            "data": {"type": "chat:message:error", "data": data}})
    }

    #[test]
    fn a_model_error_event_is_a_failure_with_the_providers_text() {
        let failed = ChatEvent::Failed("Token rate limit exceeded, please try again later.".into());

        assert_eq!(parse(event(model_error(Some(true))), "reply-1"), failed);
        // An error after a tool ran comes without `done`; the wait still ends on it.
        assert_eq!(parse(event(model_error(None)), "reply-1"), failed);
    }

    #[test]
    fn a_model_error_event_for_another_message_is_ignored() {
        assert_eq!(
            parse(event(model_error(Some(true))), "reply-2"),
            ChatEvent::Ignored
        );
    }

    /// The recorded `done: true` event of the X100 console answer.
    fn recorded_done() -> Value {
        let log: Vec<Value> = serde_json::from_str(include_str!(
            "../../../tests/fixtures/socket_x100_console.json"
        ))
        .unwrap();
        log[1].clone()
    }

    fn done_answer(event_value: Value) -> Option<String> {
        match parse(event(event_value), "MESSAGE_ID") {
            ChatEvent::Done(done) => super::super::answer_text::answer_text(&done),
            other => panic!("the done event read as {other:?}"),
        }
    }

    const RECORDED_ANSWER: &str =
        "Yes. The 2021 X100 console is part P000123 and costs $100; it\u{2019}s in stock.";

    // One part Open WebUI sends in an odd shape must not hide `done: true`, which ends the wait.
    #[test]
    fn a_done_event_with_an_odd_part_still_ends_the_wait() {
        let odd_parts: [fn(&mut Value); 6] = [
            |data| {
                data["output"][0].as_object_mut().unwrap().remove("type");
            },
            |data| data["output"][4]["content"] = Value::Null,
            |data| {
                data["output"][4]["content"][0]
                    .as_object_mut()
                    .unwrap()
                    .remove("type");
            },
            |data| data["output"][4]["content"][0]["text"] = Value::Null,
            |data| data["output"][1]["output"] = Value::Null,
            |data| data["output"] = Value::Null,
        ];
        for make_odd in odd_parts {
            let mut done = recorded_done();
            make_odd(&mut done["data"]["data"]);
            assert_eq!(done_answer(done).as_deref(), Some(RECORDED_ANSWER));
        }
    }

    #[test]
    fn an_output_item_with_no_type_is_skipped_and_the_rest_is_read() {
        let mut done = recorded_done();
        done["data"]["data"]["output"][0]
            .as_object_mut()
            .unwrap()
            .remove("type");

        let ChatEvent::Done(read) = parse(event(done), "MESSAGE_ID") else {
            panic!("the done event was not read");
        };
        let tools: Vec<_> = read
            .output()
            .iter()
            .filter_map(|item| match item {
                OutputItem::FunctionCall { name, .. } => name.as_deref(),
                _ => None,
            })
            .collect();
        assert_eq!(tools, ["dab_search_parts"]);
    }

    #[test]
    fn a_null_content_or_error_is_none() {
        let mut done = recorded_done();
        done["data"]["data"]["content"] = Value::Null;
        done["data"]["data"]["error"] = Value::Null;

        let ChatEvent::Done(read) = parse(event(done), "MESSAGE_ID") else {
            panic!("the done event was not read");
        };
        assert_eq!((read.content, read.error), (None, None));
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
