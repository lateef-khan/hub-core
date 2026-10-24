use serde::Deserialize;
use serde_json::{Map, Value};

/// The signed-in user's own profile.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct UserProfile {
    pub id: u64,
    pub email: Option<String>,
    /// The dashboard settings the user keeps, such as which sounds play. Chatwoot replaces the
    /// whole map on a change.
    #[serde(default)]
    pub ui_settings: Map<String, Value>,
}
