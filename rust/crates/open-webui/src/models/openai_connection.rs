use super::ApiType;

/// One AI connection of Open WebUI: a base URL it sends model requests to. The key is not read.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OpenAiConnection {
    /// The place in Open WebUI's list. A model's `urlIdx` is this number.
    pub index: usize,
    pub url: String,
    pub api_type: ApiType,
}
