use serde::Deserialize;

/// One extension of `GET voice-admin/v1/extensions`: a person, a queue or a dial plan.
#[derive(Deserialize)]
pub(super) struct Extension {
    pub(super) id: Option<String>,
    /// Such as `1101`.
    pub(super) number: Option<String>,
    pub(super) name: Option<String>,
    /// Such as `DIAL_PLAN` or `DIRECT_EXTENSION`.
    #[serde(rename = "type")]
    pub(super) kind: Option<String>,
}
