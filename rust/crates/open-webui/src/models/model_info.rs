use serde::Deserialize;

/// One row of the model list.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ModelInfo {
    pub id: String,
    #[serde(default)]
    pub name: Option<String>,
    /// `openai` for a model of an AI connection. Only then is `url_idx` a place in that list.
    #[serde(default)]
    pub owned_by: Option<String>,
    /// The place of the model's AI connection in Open WebUI's list (`urlIdx`).
    #[serde(default, rename = "urlIdx")]
    pub url_idx: Option<usize>,
}
