use serde::Deserialize;

/// Whether a queue visit was answered within the queue's service level.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub enum ServiceLevelMet {
    #[serde(rename = "YES")]
    Yes,
    #[serde(rename = "NO")]
    No,
    /// The visit was not answered, or the queue has no service level.
    #[serde(rename = "N/A", other)]
    NotApplicable,
}
