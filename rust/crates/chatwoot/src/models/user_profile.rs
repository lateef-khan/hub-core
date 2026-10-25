use serde::Deserialize;

use super::UiSettings;

/// The signed-in user's own profile.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct UserProfile {
    pub id: u64,
    pub email: Option<String>,
    /// Chatwoot replaces the whole map on a change.
    #[serde(default)]
    pub ui_settings: UiSettings,
}
