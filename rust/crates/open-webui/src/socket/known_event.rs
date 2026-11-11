use serde::Deserialize;

use super::{ChatCompletion, MessageError, ResponseCompletion};

/// The kinds of `events` data the SDK reads: `{type, data}`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type", content = "data")]
pub(crate) enum KnownEvent {
    /// A Responses API stream event, passed on as the provider sent it.
    #[serde(rename = "response:completion")]
    ResponseCompletion(ResponseCompletion),
    /// Open WebUI's own progress of the answer; the last one has `done: true`.
    #[serde(rename = "chat:completion")]
    ChatCompletion(ChatCompletion),
    /// The model failed, for example the provider refused the request. No `chat:completion`
    /// follows.
    #[serde(rename = "chat:message:error")]
    MessageError(MessageError),
}
