use serde::Deserialize;
use serde_with::{DefaultOnNull, serde_as};

use super::UiSettings;

/// The signed-in user's own profile.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct UserProfile {
    pub id: u64,
    pub email: Option<String>,
    /// Chatwoot replaces the whole map on a change.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub ui_settings: UiSettings,
}
