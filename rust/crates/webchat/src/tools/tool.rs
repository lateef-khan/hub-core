use serde::Deserialize;

use super::known_tool::KnownTool;

/// The tool the model called. A name this program does not know is kept, so the model can be
/// told which one.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub enum Tool {
    Known(KnownTool),
    Unknown { name: String },
}

impl Tool {
    pub fn name(&self) -> &str {
        match self {
            Self::Known(KnownTool::BusinessHours) => "business_hours",
            Self::Known(KnownTool::ListTeams) => "list_teams",
            Self::Known(KnownTool::ListContactFields) => "list_contact_fields",
            Self::Known(KnownTool::RequestHuman { .. }) => "request_human",
            Self::Unknown { name } => name,
        }
    }
}
