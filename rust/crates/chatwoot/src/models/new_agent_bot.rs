use serde::Serialize;

/// The fields of a bot to create or to change.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize)]
pub struct NewAgentBot {
    pub name: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub description: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub outgoing_url: Option<String>,
}
