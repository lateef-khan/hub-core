use serde::Deserialize;

use super::WorkingHours;

/// An inbox. Where Chatwoot gives only part of it (inside a contact), the rest is empty.
#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize)]
pub struct Inbox {
    pub id: u64,
    pub name: Option<String>,
    pub channel_type: Option<String>,
    /// A website inbox's widget token.
    pub website_token: Option<String>,
    #[serde(default)]
    pub working_hours_enabled: bool,
    /// An IANA name such as `America/Chicago`.
    pub timezone: Option<String>,
    #[serde(default)]
    pub working_hours: Vec<WorkingHours>,
}
