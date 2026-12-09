/// What the agent or the workflow said, once its run ended well.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Answer {
    /// The answer's text. A structured answer is its JSON.
    pub text: String,
    /// Agno's run, for the log and for a cancel.
    pub run_id: String,
}
