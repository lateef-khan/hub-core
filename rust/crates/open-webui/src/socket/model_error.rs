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

    use crate::socket::ChatCompletion;

    /// The recorded `done: true` data of the X100 console answer, with `error` set.
    fn done_with_error(error: Value) -> ChatCompletion {
        let log: Vec<Value> = serde_json::from_str(include_str!(
            "../../tests/fixtures/socket_x100_console.json"
        ))
        .unwrap();
        let mut data = log[1]["data"]["data"].clone();
        data["error"] = error;
        serde_json::from_value(data).unwrap()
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
