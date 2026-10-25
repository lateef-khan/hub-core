use serde::Serialize;

/// The body of a blind transfer.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct BlindTransfer<'a> {
    pub(super) dial_string: &'a str,
}
