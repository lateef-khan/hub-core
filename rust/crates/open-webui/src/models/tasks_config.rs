use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

/// Open WebUI's task settings (`/api/v1/tasks/config`): the small jobs it runs next to a chat,
/// such as titles, tags, follow-ups and autocomplete. The route takes the whole object back, so what this struct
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
    /// One extra model call per chat, to name the chat's tags.
    #[serde(rename = "ENABLE_TAGS_GENERATION")]
    pub enable_tags_generation: bool,
    /// A model call, when a chat has files or a knowledge collection, to write the search query.
    #[serde(rename = "ENABLE_RETRIEVAL_QUERY_GENERATION")]
    pub enable_retrieval_query_generation: bool,
    /// One extra model call after each answer, to suggest follow-up questions.
    #[serde(rename = "ENABLE_FOLLOW_UP_GENERATION")]
    pub enable_follow_up_generation: bool,
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
