use serde::Serialize;

/// What `POST /handoff-note` answers with.
#[derive(Debug, Serialize)]
pub struct HandoffNoteAnswer {
    /// The note as Chatwoot holds it. None when the caller has no note or is not known.
    pub note: Option<String>,
}
