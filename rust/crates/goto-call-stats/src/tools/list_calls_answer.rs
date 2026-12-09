use schemars::JsonSchema;
use serde::Serialize;

use super::ListedCall;

/// The calls of `list_calls`, newest first.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct ListCallsAnswer {
    pub time_zone: String,
    pub calls: Vec<ListedCall>,
    /// How many calls fit the ask in the whole range.
    pub matching: u32,
    /// Give this as `cursor` for the next calls; empty on the last.
    pub next_cursor: Option<String>,
    /// What the list holds and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
