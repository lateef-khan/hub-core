use schemars::JsonSchema;
use serde::Serialize;

use super::CallCounts;

/// The counts of one group.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct CallStatsRow {
    /// The group, such as `2026-09-30`, `Monday`, `14:00` or `Dana Smith (8625)`.
    pub group: String,
    #[serde(flatten)]
    pub counts: CallCounts,
}
