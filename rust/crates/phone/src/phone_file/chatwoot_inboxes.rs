use serde::Deserialize;

/// The Chatwoot inboxes the phone program uses.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ChatwootInboxes {
    /// Where the calls are written.
    pub phone_inbox: u64,
}
