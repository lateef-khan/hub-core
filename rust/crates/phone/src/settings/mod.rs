//! The program's settings, read from the environment.
//!
//! `OPENWEBUI_PHONE_*` belong to this feature. `OPENAI_API_KEY`, `CHATWOOT_URL`,
//! `CHATWOOT_ACCOUNT_ID`, `CHATWOOT_ADMIN_TOKEN`, `CHATWOOT_BOT_TOKEN` and `GOTO_*` are shared names.

mod chatwoot_settings;
mod goto_settings;
mod model_list;
mod open_ai_settings;
mod phone_number;

use secrecy::SecretString;
use std::path::PathBuf;

use hub_settings::{Answerer, SettingsError};
use serde::Deserialize;

pub use chatwoot_settings::ChatwootSettings;
pub use goto_settings::GoToSettings;
pub use open_ai_settings::OpenAiSettings;

#[derive(Debug, Clone, Deserialize)]
pub struct Settings {
    /// Who answers callers: an Open WebUI model's id, or `agno:<agent>` for an agent of the
    /// Hub's AgentOS.
    pub model: Answerer,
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
    /// The provider models, as a comma list, whose hidden copies of the Open WebUI `model` are
    /// asked in this order when it fails. Agno asks none. Setup makes the copies from the agent's `fallback_models` in
    /// `agents.yaml`; name the same models here. Blank: none are asked.
    #[serde(default, deserialize_with = "model_list::model_list")]
    pub fallback_models: Vec<String>,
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
