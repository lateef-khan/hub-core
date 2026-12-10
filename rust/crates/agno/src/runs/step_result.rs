use serde::Deserialize;
use serde_json::Value;

/// One step's result in a finished workflow, with the steps inside a Condition, a Router, a Loop
/// or a Parallel.
#[derive(Debug, Deserialize)]
pub(crate) struct StepResult {
    pub(crate) step_name: Option<String>,
    pub(crate) success: Option<bool>,
    pub(crate) error: Option<String>,
    pub(crate) content: Option<Value>,
    pub(crate) steps: Option<Vec<StepResult>>,
}
