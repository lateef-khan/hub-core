use serde::Deserialize;

use super::TransferMode;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TransferSettings {
    pub mode: TransferMode,
    /// For testing: while set, every transfer goes to this line whatever the department.
    pub test_target: Option<String>,
}
