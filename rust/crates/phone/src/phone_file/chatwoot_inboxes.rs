use serde::Deserialize;

/// The Chatwoot inboxes the phone program uses.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ChatwootInboxes {
    /// Where the calls are written.
    pub phone_inbox: u64,
    /// The inbox whose working hours the `business_hours` tool reads. Without it the tool tells
    /// the model to use the clock tool.
    pub hours_inbox: Option<u64>,
}
