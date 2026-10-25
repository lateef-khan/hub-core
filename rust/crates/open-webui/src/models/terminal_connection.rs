use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{As, DefaultOnNull, serde_as};

use crate::models::tool_server_connection::send_secret;
use crate::models::{AccessGrant, TerminalConfig};

/// One terminal connection of Open WebUI's admin settings: an Open Terminal server and the key to
/// sign in to it. A null or missing text reads as empty.
#[serde_as]
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TerminalConnection {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub id: String,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub name: String,
    /// Open WebUI uses a connection unless this is false.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub enabled: Option<bool>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub url: String,
    #[serde(
        default,
        deserialize_with = "As::<DefaultOnNull>::deserialize",
        serialize_with = "send_secret"
    )]
    pub key: SecretString,
    /// `bearer` unless it says otherwise.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub auth_type: Option<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub config: TerminalConfig,
    /// Fields Open WebUI adds that this SDK does not name, kept when the list is saved again.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}

/// Two connections are equal when every field is, the key by its value.
impl PartialEq for TerminalConnection {
    fn eq(&self, other: &Self) -> bool {
        self.id == other.id
            && self.name == other.name
            && self.enabled == other.enabled
            && self.url == other.url
            && self.key.expose_secret() == other.key.expose_secret()
            && self.auth_type == other.auth_type
            && self.config == other.config
            && self.extra == other.extra
    }
}

impl TerminalConnection {
    /// An enabled connection that signs in with a bearer key and that no group may use yet.
    pub fn bearer(
        id: impl Into<String>,
        name: impl Into<String>,
        url: impl Into<String>,
        key: SecretString,
    ) -> Self {
        Self {
            id: id.into(),
            name: name.into(),
            enabled: Some(true),
            url: url.into(),
            key,
            auth_type: Some("bearer".into()),
            config: TerminalConfig::default(),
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

    /// The shape Open WebUI v0.12.3 keeps: `routers/configs.py` TerminalServerConnection, saved
    /// with `model_dump`, and `has_connection_access` reading `config.access_grants`.
    fn saved() -> Value {
        json!({
            "id": "hub-terminal", "name": "Hub terminal", "enabled": true,
            "url": "http://open-terminal:8000", "path": "/openapi.json",
            "key": "k", "auth_type": "bearer", "forward_cookies": false,
            "config": {
                "access_grants": [{"principal_type": "group", "principal_id": "g1", "permission": "read"}],
                "chat_uploads": "filesystem"
            },
            "server_type": null, "policy_id": null
        })
    }

    // The list is written back whole, so what Open WebUI added to a connection comes back.
    #[test]
    fn keys_this_sdk_does_not_name_are_written_back() {
        let connection: TerminalConnection = serde_json::from_value(saved()).unwrap();

        assert_eq!(serde_json::to_value(&connection).unwrap(), saved());
    }

    #[test]
    fn a_connection_that_was_never_given_grants_reads_with_none() {
        let mut wire = saved();
        wire["config"] = Value::Null;

        let connection: TerminalConnection = serde_json::from_value(wire).unwrap();

        assert!(connection.config.access_grants.is_empty());
    }
}
