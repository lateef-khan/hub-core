use std::sync::{Arc, Mutex, PoisonError};

use crate::ChatRule;

/// The rules of the features that are running. The sweep reads them at every pass, so a feature
/// that starts late is swept from its start.
#[derive(Debug, Clone, Default)]
pub struct ChatRules(Arc<Mutex<Vec<ChatRule>>>);

impl ChatRules {
    pub fn add(&self, rules: impl IntoIterator<Item = ChatRule>) {
        self.0
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .extend(rules);
    }

    pub fn all(&self) -> Vec<ChatRule> {
        self.0
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .clone()
    }
}
