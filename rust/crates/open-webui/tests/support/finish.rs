use serde_json::Value;

/// When the stand-in Open WebUI has the finished reply in the saved chat.
#[derive(Clone)]
pub enum Finish {
    /// By the time the completion request returns, as Open WebUI does when the request names no
    /// socket session. The fields are merged into the reply message.
    WithTheRequest(Value),
    /// Only on the second read of the chat after the request.
    OnTheSecondRead(Value),
    /// Never: the request does not return before the caller gives up.
    Never,
}
