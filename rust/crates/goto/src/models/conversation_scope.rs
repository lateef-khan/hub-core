/// Which calls the report summaries list holds: staff-to-staff calls, or calls with a party
/// outside the company.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ConversationScope {
    Internal,
    External,
}

impl ConversationScope {
    /// The value GoTo takes in `conversationScope`.
    pub fn as_wire(self) -> &'static str {
        match self {
            Self::Internal => "INTERNAL",
            Self::External => "EXTERNAL",
        }
    }
}
