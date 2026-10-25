use serde::{Deserialize, Serialize};
use serde_with::{DefaultOnNull, serde_as};

/// The flags a user is notified for. Chatwoot replaces both lists on a change.
#[serde_as]
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotificationSettings {
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub selected_email_flags: Vec<String>,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub selected_push_flags: Vec<String>,
}
