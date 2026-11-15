use crate::ledger::Speaker;

/// What goes into the call's Chatwoot conversation, in order.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DeskMessage {
    /// Something one side said.
    Line(Speaker, String),
    /// The call goes to an extension: the note for staff, the team, then the conversation opens.
    Transfer { department: String, summary: String },
    /// The end note. The writer stops after it.
    Ended(String),
}
