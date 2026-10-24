/// Who said a seeded message.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SeedRole {
    User,
    Assistant,
}

impl SeedRole {
    pub(crate) fn as_str(self) -> &'static str {
        match self {
            Self::User => "user",
            Self::Assistant => "assistant",
        }
    }
}
