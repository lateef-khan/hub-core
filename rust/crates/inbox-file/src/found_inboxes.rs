use crate::FoundInbox;

/// The inboxes a feature asked for: those Chatwoot has one of, the names it does not have yet, and
/// the names more than one Chatwoot inbox has.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FoundInboxes {
    pub found: Vec<FoundInbox>,
    pub missing: Vec<String>,
    pub same_name: Vec<String>,
}

impl FoundInboxes {
    pub fn ids(&self) -> Vec<u64> {
        self.found.iter().map(|inbox| inbox.id).collect()
    }

    /// What the log and `/health` say about the inboxes left out, if any.
    pub fn note(&self) -> Option<String> {
        let mut parts = Vec::new();

        if !self.missing.is_empty() {
            parts.push(format!(
                "Chatwoot has no inbox named {}, so it is left out until the next start (run `just chatwoot setup`, or connect it in Chatwoot)",
                quoted(&self.missing)
            ));
        }

        if !self.same_name.is_empty() {
            parts.push(format!(
                "Chatwoot has more than one inbox named {}, so it is left out until the next start (rename all but one in Chatwoot)",
                quoted(&self.same_name)
            ));
        }

        if parts.is_empty() {
            return None;
        }

        Some(parts.join("; "))
    }
}

fn quoted(names: &[String]) -> String {
    names
        .iter()
        .map(|name| format!("'{name}'"))
        .collect::<Vec<_>>()
        .join(", ")
}
