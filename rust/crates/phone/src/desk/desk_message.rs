use crate::ledger::Speaker;

/// What goes into the call's Chatwoot conversation, in order.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DeskMessage {
    /// Something one side said.
    Line(Speaker, String),
    /// The call goes to a department: the note for staff, the team, then the conversation opens.
    Transfer { department: String, summary: String },
    /// The model asked for staff while the office was closed: the same note for staff, saying the
    /// call was not put through. The team and the conversation's status stay as they are.
    NotPutThrough { department: String, summary: String },
    /// A private note for staff, such as a tool that failed.
    Note(String),
    /// The end note. The writer stops after it.
    Ended(String),
}
