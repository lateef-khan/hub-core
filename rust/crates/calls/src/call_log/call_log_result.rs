use std::fmt;

/// What copying one call did.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum CallLogResult {
    /// The note was posted.
    Copied,
    /// The conversation already had the call's note.
    AlreadyCopied,
    /// The call is not worth a note.
    Skipped,
    /// GoTo still had no report after every wait. The next catch-up pass copies it.
    NotReady,
}

impl fmt::Display for CallLogResult {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        fmt::Debug::fmt(self, formatter)
    }
}
