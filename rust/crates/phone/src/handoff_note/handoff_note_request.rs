use serde::Deserialize;

/// The body of `POST /handoff-note`.
#[derive(Debug, Deserialize)]
pub struct HandoffNoteRequest {
    /// The caller's number in E.164, as Chatwoot holds it on the contact.
    pub caller_number: String,
}
