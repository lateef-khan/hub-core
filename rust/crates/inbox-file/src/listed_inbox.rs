use crate::AnsweredBy;

/// One line of the inbox file.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ListedInbox {
    /// The inbox's name in Chatwoot.
    pub name: String,
    pub answered_by: AnsweredBy,
}
