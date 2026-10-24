use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::Secret;
use crate::models::{AccessGrant, ToolServerConfig, ToolServerInfo};

/// One tool server connection of Open WebUI's admin settings.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ToolServerConnection {
    pub url: String,
    #[serde(default)]
    pub path: String,
    /// `mcp` or `openapi`.
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub auth_type: String,
    #[serde(default)]
    pub key: Secret,
    /// Extra headers sent to the server, such as an API key.
    #[serde(default)]
    pub headers: BTreeMap<String, Secret>,
    pub info: ToolServerInfo,
    pub config: ToolServerConfig,
    /// Fields Open WebUI adds that this SDK does not name, kept when the list is saved again.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

impl ToolServerConnection {
    /// An enabled MCP connection with no authentication, no header and no filter.
    pub fn mcp(
        id: impl Into<String>,
        name: impl Into<String>,
        description: impl Into<String>,
        url: impl Into<String>,
    ) -> Self {
        Self {
            url: url.into(),
            path: String::new(),
            kind: "mcp".into(),
            auth_type: "none".into(),
            key: Secret::default(),
            headers: BTreeMap::new(),
            info: ToolServerInfo {
                id: id.into(),
                name: name.into(),
                description: description.into(),
            },
            config: ToolServerConfig {
                enable: true,
                function_name_filter_list: Vec::new(),
                access_grants: Vec::new(),
            },
            extra: Map::new(),
        }
    }

    /// Lets the group use the connection.
    pub fn grant_read(&mut self, group_id: impl Into<String>) {
        self.config
            .access_grants
            .push(AccessGrant::group_read(group_id));
    }
}
