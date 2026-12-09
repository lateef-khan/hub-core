use serde::Deserialize;

/// One call queue of `GET voice-admin/v1/call-queues`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CallQueue {
    pub id: Option<String>,
    /// Such as `1101`.
    pub extension_number: Option<String>,
    pub name: Option<String>,
    /// `BASIC` or `ICR`.
    #[serde(rename = "type")]
    pub kind: Option<String>,
}
