use std::path::PathBuf;

use serde::Deserialize;

/// The one setting of the inbox file, shared by every feature that writes in an inbox.
#[derive(Debug, Clone, Deserialize)]
pub(crate) struct InboxFileSettings {
    /// `OPENWEBUI_HUB_INBOX_FILE`: where the company's inbox file is in the container.
    pub inbox_file: PathBuf,
}
