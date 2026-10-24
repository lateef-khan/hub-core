use crate::models::SeedRole;

/// A past message a new chat starts with.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SeedMessage {
    pub role: SeedRole,
    pub content: String,
}

impl SeedMessage {
    pub fn user(content: impl Into<String>) -> Self {
        Self {
            role: SeedRole::User,
            content: content.into(),
        }
    }

    pub fn assistant(content: impl Into<String>) -> Self {
        Self {
            role: SeedRole::Assistant,
            content: content.into(),
        }
    }
}
