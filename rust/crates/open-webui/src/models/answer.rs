/// What the model said, once it is done.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Answer {
    pub text: String,
    /// The reply's message in the chat, which a later question can hang under.
    pub reply_id: String,
}
