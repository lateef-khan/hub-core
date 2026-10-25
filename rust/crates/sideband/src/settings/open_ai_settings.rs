use hub_settings::SettingsError;
use open_webui::Secret;
use serde::Deserialize;

/// The shared OpenAI settings.
#[derive(Debug, Clone, Deserialize)]
pub struct OpenAiSettings {
    /// The key that accepts and ends calls.
    pub api_key: Secret,
}

impl OpenAiSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENAI_")
    }
}
