use std::collections::BTreeMap;

use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize, Serializer};
use serde_json::{Map, Value};
use serde_with::{As, DefaultOnNull, serde_as};

use crate::models::{AccessGrant, ToolServerConfig, ToolServerInfo};

/// One tool server connection of Open WebUI's admin settings. A null or missing field reads as
/// empty, so one odd connection does not fail the list. A value of another type still fails it:
/// the list is written back whole, and reading such a value as empty would wipe it.
#[serde_as]
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ToolServerConnection {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub url: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub path: String,
    /// `mcp` or `openapi`.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(rename = "type", default)]
    pub kind: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub auth_type: String,
    #[serde(
        default,
        deserialize_with = "As::<DefaultOnNull>::deserialize",
        serialize_with = "send_secret"
    )]
    pub key: SecretString,
    /// Extra headers sent to the server, such as an API key.
    #[serde(
        default,
        deserialize_with = "As::<DefaultOnNull>::deserialize",
        serialize_with = "send_headers"
    )]
    pub headers: BTreeMap<String, SecretString>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub info: ToolServerInfo,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub config: ToolServerConfig,
    /// Fields Open WebUI adds that this SDK does not name, kept when the list is saved again.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

/// The connection list is saved with its secrets, because Open WebUI keeps them there.
pub(crate) fn send_secret<S: Serializer>(
    secret: &SecretString,
    serializer: S,
) -> Result<S::Ok, S::Error> {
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
                extra: Map::new(),
            },
            config: ToolServerConfig {
                enable: true,
                ..ToolServerConfig::default()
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

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    /// The connection setup wrote for the public agent in the experiment.
    fn recorded() -> Value {
        json!({
            "url": "https://dab.example.test/mcp",
            "path": "",
            "type": "mcp",
            "auth_type": "none",
            "key": "",
            "headers": {"CF-Access-Client-Id": "dummy-id"},
            "info": {"id": "dab-guest", "name": "dab guest", "description": "dab tools of the guest agent"},
            "config": {
                "enable": true,
                "function_name_filter_list": "find_model,search_parts",
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}]
            }
        })
    }

    // The list is written back whole, so keys Open WebUI adds to another program's connection
    // come back as they were.
    #[test]
    fn unknown_config_and_info_keys_are_written_back() {
        let mut wire = recorded();
        wire["config"]["spec_type"] = json!("url");
        wire["info"]["oauth_client_info"] = json!({"client_id": "c1"});
        wire["spec"] = json!("");

        let connection: ToolServerConnection = serde_json::from_value(wire.clone()).unwrap();

        assert_eq!(serde_json::to_value(&connection).unwrap(), wire);
    }

    #[test]
    fn null_fields_read_as_empty() {
        let mut wire = recorded();
        wire["key"] = Value::Null;
        wire["headers"] = Value::Null;
        wire["path"] = Value::Null;
        wire["info"]["description"] = Value::Null;
        wire["config"]["function_name_filter_list"] = Value::Null;
        wire["config"]["access_grants"] = Value::Null;

        let connection: ToolServerConnection = serde_json::from_value(wire).unwrap();

        assert_eq!(connection.key.expose_secret(), "");
        assert!(connection.headers.is_empty());
        assert_eq!(connection.path, "");
        assert_eq!(connection.info.description, "");
        assert!(connection.config.function_name_filter_list.is_empty());
        assert!(connection.config.access_grants.is_empty());
        assert_eq!(connection.info.id, "dab-guest");
    }

    #[test]
    fn a_connection_with_no_info_or_config_reads() {
        let mut wire = recorded();
        wire["info"] = Value::Null;
        wire.as_object_mut().unwrap().remove("config");

        let connection: ToolServerConnection = serde_json::from_value(wire).unwrap();

        assert_eq!(connection.info, ToolServerInfo::default());
        assert_eq!(connection.config, ToolServerConfig::default());
        assert_eq!(connection.url, "https://dab.example.test/mcp");
    }
}
