use serde::Deserialize;

/// A participant that is a staff phone line, or a queue agent on one.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LineParticipant {
    /// The line's id, which [`crate::models::LineOwner`] names its owner by.
    pub line_id: Option<String>,
    /// The extension, such as `8625`.
    pub extension_number: Option<String>,
    /// The name GoTo shows for the line.
    pub name: Option<String>,
    /// The owner's user key; call reports carry it, call events do not.
    pub user_key: Option<String>,
}
