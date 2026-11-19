use std::collections::BTreeMap;

use serde::Deserialize;

/// An MCP server an agent may use.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Server {
    pub url: String,
    /// Header name to the name of the environment variable that holds its value.
    #[serde(default)]
    pub headers: BTreeMap<String, String>,
    /// Header name to the start of the name of a variable each agent has for itself: the agent
    /// `mail-drafter` sends `<NAME>_MAIL_DRAFTER`. So each agent signs in to the server as its own
    /// user, and one agent's key cannot be given to another by a typo.
    #[serde(default)]
    pub agent_headers: BTreeMap<String, String>,
}
