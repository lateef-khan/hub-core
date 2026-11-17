use crate::FoundInbox;

/// The inboxes a feature asked for: those Chatwoot has, and the names it does not have yet.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FoundInboxes {
    pub found: Vec<FoundInbox>,
    pub missing: Vec<String>,
}

impl FoundInboxes {
    pub fn ids(&self) -> Vec<u64> {
        self.found.iter().map(|inbox| inbox.id).collect()
    }

    /// What the log and `/health` say about the inboxes left out, if any.
    pub fn note(&self) -> Option<String> {
        if self.missing.is_empty() {
            return None;
        }

        Some(format!(
            "Chatwoot has no inbox named {}, so it is left out until the next start (run `just chatwoot setup`, or connect it in Chatwoot)",
            self.missing
                .iter()
                .map(|name| format!("'{name}'"))
                .collect::<Vec<_>>()
                .join(", ")
        ))
    }
}
