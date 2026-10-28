use serde::Deserialize;

use super::RawText;

/// Open WebUI sends a model's error as text, as `{content: text}`, or passes on the provider's
/// own shape (`{message: text}`, `{detail: text}`). Any other shape is kept as its JSON text, so
/// the reason is never lost.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub(crate) enum ModelError {
    Text(String),
    Content { content: String },
    Message { message: String },
    Detail { detail: String },
    Raw(RawText),
}

impl ModelError {
    pub(crate) fn message(&self) -> String {
        let text = match self {
            Self::Text(text)
            | Self::Content { content: text }
            | Self::Message { message: text }
            | Self::Detail { detail: text }
            | Self::Raw(RawText(text)) => text,
        };
        if text.trim().is_empty() {
            "Open WebUI gave no reason".to_owned()
        } else {
            text.clone()
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use crate::chats::Chat;
    use crate::completions::Reply;

    #[derive(serde::Deserialize)]
    struct Record {
        chat: Chat,
    }

    /// The reply Open WebUI v0.12.3 saved after a tool call, with `error` set.
    fn done_with_error(error: Value) -> Reply {
        let record: Record = serde_json::from_str(include_str!(
            "../../tests/fixtures/saved_chat_tool_answer.json"
        ))
        .unwrap();
        let mut reply = record
            .chat
            .history
            .messages
            .into_values()
            .find(|message| message.role == "assistant")
            .unwrap();
        reply.extra.insert("error".into(), error);
        Reply::of(&reply)
    }

    fn reason(error: Value) -> String {
        done_with_error(error).error.unwrap().message()
    }

    #[test]
    fn open_webui_s_own_shapes_give_their_text() {
        assert_eq!(reason(json!("Rate limit exceeded")), "Rate limit exceeded");
        assert_eq!(
            reason(json!({"content": "Rate limit exceeded"})),
            "Rate limit exceeded"
        );
    }

    // The provider's error object and a web framework's `detail`, as Open WebUI passes them on.
    #[test]
    fn message_and_detail_give_their_text() {
        assert_eq!(
            reason(json!({"message": "Rate limit exceeded", "type": "requests"})),
            "Rate limit exceeded"
        );
        assert_eq!(
            reason(json!({"content": null, "detail": "Model not found"})),
            "Model not found"
        );
    }

    #[test]
    fn any_other_shape_gives_its_json_text() {
        assert_eq!(
            reason(json!({"code": 429, "param": null})),
            r#"{"code":429,"param":null}"#
        );
    }
}
