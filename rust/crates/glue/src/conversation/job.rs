/// One visitor message waiting for an answer.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Job {
    pub conversation: u64,
    /// The Chatwoot message id.
    pub message: u64,
    pub question: String,
}
