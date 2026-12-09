use serde::Deserialize;
use serde_json::Value;

use super::step_result::StepResult;
use super::tool_call::ToolCall;

/// The fields of an event's `data` that the client reads; the others are ignored.
#[derive(Debug, Default, Deserialize)]
pub(crate) struct EventData {
    pub(crate) run_id: Option<String>,
    /// 0 for the run itself; more for a workflow nested in it.
    #[serde(default)]
    pub(crate) nested_depth: u32,
    pub(crate) content: Option<Value>,
    pub(crate) tool: Option<ToolCall>,
    pub(crate) reason: Option<String>,
    pub(crate) error: Option<String>,
    pub(crate) step_results: Option<Vec<StepResult>>,
}
