use super::ToolRun;

/// What the model said, once it is done.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Answer {
    pub text: String,
    /// The reply's message in the chat, which a later question can hang under.
    pub reply_id: String,
    /// The tools the model called, in the order it called them.
    pub tools: Vec<ToolRun>,
}
