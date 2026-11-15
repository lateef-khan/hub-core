use serde::Deserialize;

use super::{ExtensionPattern, TransferMode};

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TransferSettings {
    pub mode: TransferMode,
    /// For testing: while set, every transfer goes to this line whatever the extension.
    pub test_target: Option<String>,
    /// The extensions the model may put a call through to: a regular expression that must match
    /// all of the extension. Three to five digits when not set. A number outside the office
    /// never matches, so the model cannot send a caller to one.
    #[serde(default)]
    pub extension_pattern: ExtensionPattern,
    /// Where a call goes when the model cannot answer. Without it, the department `operator` of
    /// `departments`, and with neither the caller is not put through.
    pub failure_extension: Option<String>,
}
