use serde_json::{Map, Value};

/// A model record as setup wants it. Fields not named here are left as they are on an update.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct ModelSpec {
    pub id: String,
    pub name: String,
    /// The model this one is built on. `None` makes a record for the provider's own model.
    pub base_model_id: Option<String>,
    pub system_prompt: Option<String>,
    /// Further model parameters, merged next to the system prompt.
    pub params: Map<String, Value>,
    /// Tool ids, such as `server:mcp:<connection id>` or a Python tool's id.
    pub tool_ids: Vec<String>,
    /// Kept out of the model list; for a base model that is only built upon.
    pub hidden: bool,
    /// Groups that may use the model.
    pub read_group_ids: Vec<String>,
}
