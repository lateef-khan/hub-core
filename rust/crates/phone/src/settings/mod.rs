//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_PHONE_*` belong to this feature. `OPENAI_API_KEY`, `CHATWOOT_URL`,
//! `CHATWOOT_ACCOUNT_ID`, `CHATWOOT_ADMIN_TOKEN` and `GOTO_*` are shared names.

mod chatwoot_settings;
mod goto_settings;
mod open_ai_settings;
mod phone_number;

use secrecy::SecretString;
use std::path::PathBuf;

use hub_settings::SettingsError;
use serde::Deserialize;

use crate::voice_provider::VoiceProviderKind;

pub use chatwoot_settings::ChatwootSettings;
pub use goto_settings::GoToSettings;
pub use open_ai_settings::OpenAiSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// The voice service that answers the calls; `openai` is the only one, and the default.
    #[serde(default)]
    pub voice_provider: VoiceProviderKind,
    /// The Open WebUI model that answers callers.
    pub model: String,
    /// OpenAI's signing secret for the incoming-call webhook (`whsec_...`).
    pub webhook_secret: SecretString,
    /// The company's `voice/phone.yaml`.
    pub file: PathBuf,
    /// What the voice is told to be.
    pub instructions_file: PathBuf,
    /// What the voice says first.
    pub greeting_file: PathBuf,
    /// The number of a caller whose own does not come through, in E.164.
    #[serde(deserialize_with = "phone_number::phone_number")]
    pub fallback_number: String,
    /// How long one answer may take before the caller is told it failed.
    #[serde(default = "default_answer_wait_seconds")]
    pub answer_wait_seconds: u64,
}

fn default_answer_wait_seconds() -> u64 {
    120
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_PHONE_")
    }
}

#[cfg(test)]
mod tests;
