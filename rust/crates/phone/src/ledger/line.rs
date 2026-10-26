use super::Speaker;

/// One closed line of the call, as it goes into the call's conversation.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Line {
    pub speaker: Speaker,
    pub text: String,
}
