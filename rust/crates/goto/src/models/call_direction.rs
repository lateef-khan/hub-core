use serde::Deserialize;

/// Which way a call goes. GoTo files a staff-to-staff call as outbound.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum CallDirection {
    Inbound,
    Outbound,
    /// A direction GoTo added after this SDK was written.
    #[serde(other)]
    Other,
}
