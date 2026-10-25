use super::ClientEvent;

/// What an append gives the voice: words to read to the caller, or notes only the voice sees.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AppendKind {
    Commentary,
    Thinking,
}

impl AppendKind {
    pub(super) fn event(self, delegation_id: Option<String>, content: String) -> ClientEvent {
        match self {
            Self::Commentary => ClientEvent::CommentaryAppend {
                delegation_id,
                content,
            },
            Self::Thinking => ClientEvent::ThinkingAppend {
                delegation_id,
                content,
            },
        }
    }
}
