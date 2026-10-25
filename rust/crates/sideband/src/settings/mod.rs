//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_SIDEBAND_*` belong to this program. `OPENAI_API_KEY`, `CHATWOOT_URL`,
//! `CHATWOOT_ACCOUNT_ID`, `CHATWOOT_ADMIN_TOKEN` and `GOTO_*` are shared names.

mod chatwoot_settings;
mod goto_settings;
mod open_ai_settings;
mod phone_number;

use secrecy::SecretString;
use std::path::PathBuf;

use hub_settings::SettingsError;
use serde::Deserialize;
use url::Url;

pub use chatwoot_settings::ChatwootSettings;
pub use goto_settings::GoToSettings;
pub use open_ai_settings::OpenAiSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// Open WebUI's address.
    pub url: Url,
    /// The API key of the Open WebUI account the program asks as.
    pub token: SecretString,
    /// The Open WebUI model that answers callers.
    pub model: String,
    /// OpenAI's signing secret for the incoming-call webhook (`whsec_...`).
    pub webhook_secret: SecretString,
    /// The company's `voice/phone.yaml`.
    pub phone_file: PathBuf,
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
    /// The port of the incoming-call webhook, the only door that faces the internet.
    #[serde(default = "default_webhook_port")]
    pub webhook_port: u16,
    /// The port of the tools the model calls, for the private network only.
    #[serde(default = "default_tool_port")]
    pub tool_port: u16,
}

fn default_answer_wait_seconds() -> u64 {
    120
}

fn default_webhook_port() -> u16 {
    8792
}

fn default_tool_port() -> u16 {
    8790
}

impl Settings {
    pub fn load() -> Result<Self, SettingsError> {
        hub_settings::load("OPENWEBUI_SIDEBAND_")
    }
}

#[cfg(test)]
mod tests;
