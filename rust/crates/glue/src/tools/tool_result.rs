use chatwoot::models::OfficeHours;
use serde::Serialize;

use super::field_row::FieldRow;
use super::team_row::TeamRow;

/// What a tool gives the model.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(untagged)]
pub enum ToolResult {
    Text(String),
    Teams(Vec<TeamRow>),
    Fields(Vec<FieldRow>),
    Hours(OfficeHours),
}
