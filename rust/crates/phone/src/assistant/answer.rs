/// What the model said.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Answer {
    pub text: String,
    /// The reply's id, which the next question goes under: Open WebUI's message, or Agno's run.
    pub reply_id: String,
}
