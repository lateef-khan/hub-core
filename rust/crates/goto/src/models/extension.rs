use serde::Deserialize;

/// One extension of `GET voice-admin/v1/extensions`: a person, a queue or a dial plan.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Extension {
    pub id: Option<String>,
    /// Such as `1101`.
    pub number: Option<String>,
    pub name: Option<String>,
    /// Such as `DIAL_PLAN` or `DIRECT_EXTENSION`.
    #[serde(rename = "type")]
    pub kind: Option<String>,
}
