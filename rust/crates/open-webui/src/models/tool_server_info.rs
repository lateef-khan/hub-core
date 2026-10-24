use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct ToolServerInfo {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub description: String,
}
