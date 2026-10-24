use serde::Deserialize;

use crate::Secret;

/// A bot that answers conversations in the inboxes it is set on.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct AgentBot {
    pub id: u64,
    pub name: Option<String>,
    pub description: Option<String>,
    pub outgoing_url: Option<String>,
    pub bot_type: Option<String>,
    /// Only the account's own bots have one.
    pub access_token: Option<Secret>,
}
