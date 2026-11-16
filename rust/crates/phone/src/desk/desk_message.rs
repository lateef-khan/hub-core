use crate::ledger::Speaker;

/// What goes into the call's Chatwoot conversation, in order.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DeskMessage {
    /// Something one side said.
    Line(Speaker, String),
    /// The call goes to an extension: the private note, which is posted as it is, the team of
    /// that name when there is one, then the conversation opens.
    Transfer { note: String, team: Option<String> },
    /// The end note. The writer stops after it.
    Ended(String),
}
