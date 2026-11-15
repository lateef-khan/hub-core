//! The company's `voice/phone.yaml`: which Chatwoot inboxes the calls use, how a call is put
//! through to staff and to which extensions, and how long a leftover call chat lives.

mod chatwoot_inboxes;
mod extension_pattern;
mod phone_file_error;
mod transfer_line;
mod transfer_mode;
mod transfer_refusal;
mod transfer_settings;

use std::collections::BTreeMap;
use std::path::Path;

use serde::Deserialize;

pub use chatwoot_inboxes::ChatwootInboxes;
pub use extension_pattern::ExtensionPattern;
pub use phone_file_error::PhoneFileError;
pub use transfer_line::TransferLine;
pub use transfer_mode::TransferMode;
pub use transfer_refusal::TransferRefusal;
pub use transfer_settings::TransferSettings;

/// The listed department a call goes to when the model cannot answer, unless the phone file
/// names a `failure_extension`.
const FALLBACK_DEPARTMENT: &str = "operator";

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PhoneFile {
    pub chatwoot: ChatwootInboxes,
    pub transfer: TransferSettings,
    /// Optional names for extensions, `name: extension`. They name the department in the note for
    /// staff, and each is checked against the phone system at start. The model reads where to
    /// transfer in its own documents and gives the extension.
    #[serde(default)]
    pub departments: BTreeMap<String, String>,
    /// A call chat idle for longer than this is a leftover of a crash; no call lasts that long.
    #[serde(default = "default_call_chat_idle_minutes")]
    pub call_chat_idle_minutes: u64,
}

fn default_call_chat_idle_minutes() -> u64 {
    60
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

    /// Where a call is put through to, for the extension the model gave. Only an extension the
    /// phone file's `extension_pattern` allows goes through; a number outside the office never
    /// does, whatever the model says.
    pub fn transfer_line(&self, asked: &str) -> Result<TransferLine, TransferRefusal> {
        let asked = asked.trim();
        if !self.transfer.extension_pattern.allows(asked) {
            return Err(TransferRefusal::NotAllowed);
        }
        self.line_to(asked).ok_or(TransferRefusal::NoLine)
    }

    /// Where a call goes when the model cannot answer. None when nothing dialable is set up, so
    /// the caller is not sent to a line that cannot ring.
    pub fn failure_line(&self) -> Option<TransferLine> {
        let extension = match self.transfer.failure_extension.as_deref() {
            Some(extension) => extension,
            None => self.departments.get(FALLBACK_DEPARTMENT)?,
        };
        self.line_to(extension.trim())
    }

    /// The line for `extension`, named by the department that lists it, else by the extension.
    /// A test target replaces what is dialed.
    fn line_to(&self, extension: &str) -> Option<TransferLine> {
        let department = self
            .departments
            .iter()
            .find(|(_, listed)| listed.trim() == extension)
            .map_or_else(
                || format!("extension {extension}"),
                |(name, _)| name.clone(),
            );
        let dialed = match self.transfer.test_target.as_deref().map(str::trim) {
            Some(target) if !target.is_empty() => goto::dial_string(target)?,
            _ => is_dialable(extension).then(|| extension.to_owned())?,
        };
        Some(TransferLine {
            department,
            extension: dialed,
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
