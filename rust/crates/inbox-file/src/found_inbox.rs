use crate::AnsweredBy;

/// A listed inbox, with the id Chatwoot gave it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FoundInbox {
    pub id: u64,
    pub name: String,
    pub answered_by: AnsweredBy,
}
