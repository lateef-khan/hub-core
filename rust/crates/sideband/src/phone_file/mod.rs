//! The company's `voice/phone.yaml`: which Chatwoot inboxes the calls use, and how long a
//! leftover call chat lives.

mod chatwoot_inboxes;

use std::path::Path;

use serde::Deserialize;

pub use chatwoot_inboxes::ChatwootInboxes;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PhoneFile {
    pub chatwoot: ChatwootInboxes,
    /// A call chat idle for longer than this is a leftover of a crash; no call lasts that long.
    #[serde(default = "default_call_chat_idle_minutes")]
    pub call_chat_idle_minutes: u64,
}

fn default_call_chat_idle_minutes() -> u64 {
    60
}

#[derive(Debug, thiserror::Error)]
pub enum PhoneFileError {
    #[error("could not read {path}: {reason}")]
    Read { path: String, reason: String },
    #[error("{path} is not a valid phone file: {reason}")]
    Parse { path: String, reason: String },
}

impl PhoneFile {
    pub fn read(path: &Path) -> Result<Self, PhoneFileError> {
        let shown = path.display().to_string();
        let text = std::fs::read_to_string(path).map_err(|error| PhoneFileError::Read {
            path: shown.clone(),
            reason: error.to_string(),
        })?;
        Self::parse(&text).map_err(|reason| PhoneFileError::Parse {
            path: shown,
            reason,
        })
    }

    pub fn parse(text: &str) -> Result<Self, String> {
        serde_norway::from_str(text).map_err(|error| error.to_string())
    }
}

#[cfg(test)]
mod tests;
