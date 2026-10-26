use hub_settings::SettingsError;
use secrecy::SecretString;
use serde::Deserialize;

/// The shared OpenAI settings.
#[derive(Debug, Clone, Deserialize)]
pub struct OpenAiSettings {
    /// The key that accepts and ends calls.
    pub api_key: SecretString,
}

impl OpenAiSettings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENAI_")
    }
}
