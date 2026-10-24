//! The company's `voice/phone.yaml`: which Chatwoot inboxes the calls use, who puts a call
//! through to staff and to which extension, and how long a leftover call chat lives.

mod chatwoot_inboxes;
mod transfer_line;
mod transfer_mode;
mod transfer_settings;

use std::collections::BTreeMap;
use std::path::Path;

use serde::Deserialize;

pub use chatwoot_inboxes::ChatwootInboxes;
pub use transfer_line::TransferLine;
pub use transfer_mode::TransferMode;
pub use transfer_settings::TransferSettings;

/// The department a call goes to when the model names none, or one that is not listed.
const FALLBACK_DEPARTMENT: &str = "operator";

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PhoneFile {
    pub chatwoot: ChatwootInboxes,
    pub transfer: TransferSettings,
    /// Each department's extension. The model picks a department by name.
    #[serde(default)]
    pub departments: BTreeMap<String, String>,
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

    /// The department a call goes to: the one the model named when it is listed (in any
    /// letter case), else the operator. Spelled as the file spells it.
    pub fn department_for(&self, asked: Option<&str>) -> String {
        asked
            .and_then(|asked| {
                self.departments
                    .keys()
                    .find(|listed| listed.eq_ignore_ascii_case(asked.trim()))
            })
            .map_or_else(|| FALLBACK_DEPARTMENT.to_owned(), Clone::clone)
    }

    /// Where a call for `asked` is put through to. None when nothing dialable is set up, so
    /// the caller is asked to call again instead of being sent to a line that cannot ring.
    pub fn transfer_line(&self, asked: Option<&str>) -> Option<TransferLine> {
        let department = self.department_for(asked);
        let extension = match self.transfer.test_target.as_deref().map(str::trim) {
            Some(target) if !target.is_empty() => goto::dial_string(target)?,
            _ => {
                let listed = self
                    .departments
                    .get(&department)
                    .or_else(|| self.departments.get(FALLBACK_DEPARTMENT))?;
                let listed = listed.trim();
                is_dialable(listed).then(|| listed.to_owned())?
            }
        };
        Some(TransferLine {
            department,
            extension,
        })
    }

    pub fn parse(text: &str) -> Result<Self, String> {
        serde_norway::from_str(text).map_err(|error| error.to_string())
    }
}

/// Digits, `*` and `#`: what a phone system can dial.
pub fn is_dialable(value: &str) -> bool {
    !value.is_empty()
        && value
            .chars()
            .all(|c| c.is_ascii_digit() || matches!(c, '*' | '#'))
}

#[cfg(test)]
mod tests;
