use serde::Deserialize;

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct MessageSender {
    pub id: Option<u64>,
    pub name: Option<String>,
    pub available_name: Option<String>,
    /// `contact`, `user` or `agent_bot`.
    #[serde(rename = "type")]
    pub kind: Option<String>,
}
