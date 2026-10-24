/// What an append gives the voice: words to read to the caller, or notes only the voice sees.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AppendKind {
    Commentary,
    Thinking,
}

impl AppendKind {
    pub(super) fn event_type(self) -> &'static str {
        match self {
            Self::Commentary => "session.commentary.append",
            Self::Thinking => "session.thinking.append",
        }
    }
}
