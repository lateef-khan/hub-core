use serde::Deserialize;

/// Chatwoot wraps many answers as `{"payload": ...}`.
#[derive(Debug, Deserialize)]
pub(crate) struct Payload<T> {
    pub payload: T,
}
