use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// Open WebUI's task settings (`/api/v1/tasks/config`): the small jobs it runs next to a chat,
/// such as titles and autocomplete. The route takes the whole object back, so what this struct
/// does not name is kept in `extra` and posted as it was read.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TasksConfig {
    /// The model that runs the tasks of a chat with a local model. Blank: the chat's own model.
    #[serde(rename = "TASK_MODEL")]
    pub task_model: Option<String>,
    /// The same for a chat with an external (OpenAI-compatible) model.
    #[serde(rename = "TASK_MODEL_EXTERNAL")]
    pub task_model_external: Option<String>,
    #[serde(rename = "ENABLE_AUTOCOMPLETE_GENERATION")]
    pub enable_autocomplete_generation: bool,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
