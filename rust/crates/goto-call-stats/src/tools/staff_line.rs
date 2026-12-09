use schemars::JsonSchema;
use serde::Serialize;

/// A staff phone line.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct StaffLine {
    /// The name GoTo shows for the line.
    pub name: String,
    /// Such as `8625`.
    pub extension: String,
}
