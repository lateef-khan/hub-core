use std::collections::BTreeMap;

use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize, Serializer};
use serde_json::{Map, Value};

use crate::models::{AccessGrant, ToolServerConfig, ToolServerInfo};

/// One tool server connection of Open WebUI's admin settings.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ToolServerConnection {
    pub url: String,
    #[serde(default)]
    pub path: String,
    /// `mcp` or `openapi`.
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub auth_type: String,
    #[serde(default, serialize_with = "send_secret")]
    pub key: SecretString,
    /// Extra headers sent to the server, such as an API key.
    #[serde(default, serialize_with = "send_headers")]
    pub headers: BTreeMap<String, SecretString>,
    pub info: ToolServerInfo,
    pub config: ToolServerConfig,
    /// Fields Open WebUI adds that this SDK does not name, kept when the list is saved again.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

/// The connection list is saved with its secrets, because Open WebUI keeps them there.
fn send_secret<S: Serializer>(secret: &SecretString, serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(secret.expose_secret())
}

fn send_headers<S: Serializer>(
    headers: &BTreeMap<String, SecretString>,
    serializer: S,
) -> Result<S::Ok, S::Error> {
    serializer.collect_map(
        headers
            .iter()
            .map(|(name, value)| (name, value.expose_secret())),
    )
}

/// Two connections are equal when every field is, secrets by their value.
impl PartialEq for ToolServerConnection {
    fn eq(&self, other: &Self) -> bool {
        self.url == other.url
            && self.path == other.path
            && self.kind == other.kind
            && self.auth_type == other.auth_type
            && self.key.expose_secret() == other.key.expose_secret()
            && self.headers.len() == other.headers.len()
            && self.headers.iter().all(|(name, value)| {
                other
                    .headers
                    .get(name)
                    .is_some_and(|theirs| theirs.expose_secret() == value.expose_secret())
            })
            && self.info == other.info
            && self.config == other.config
            && self.extra == other.extra
    }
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
            key: SecretString::default(),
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
