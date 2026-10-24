use serde::{Deserialize, Serialize};

/// The flags a user is notified for. Chatwoot replaces both lists on a change.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotificationSettings {
    #[serde(default)]
    pub selected_email_flags: Vec<String>,
    #[serde(default)]
    pub selected_push_flags: Vec<String>,
}
