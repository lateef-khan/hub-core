use serde::Deserialize;

use super::EventData;

/// One `events` message Open WebUI sends on the socket: `{chat_id, message_id, data}`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub(crate) struct SocketEvent {
    pub chat_id: Option<String>,
    /// The reply the event belongs to.
    pub message_id: Option<String>,
    pub data: EventData,
}
