use std::sync::Arc;

/// Why a tool gave no answer.
#[derive(Debug, thiserror::Error)]
pub enum StatsError {
    /// The ask cannot be answered as it is. The text says what to change.
    #[error("{0}")]
    Ask(String),
    /// Shared, because callers waiting on one directory read all get its error.
    #[error("GoTo did not answer: {0}")]
    GoTo(Arc<goto::Error>),
    /// GoTo refused for a reason a person can act on. The text says what to do.
    #[error("{0}")]
    Refused(String),
}

impl From<goto::Error> for StatsError {
    fn from(error: goto::Error) -> Self {
        Self::GoTo(Arc::new(error))
    }
}

impl From<Arc<goto::Error>> for StatsError {
    fn from(error: Arc<goto::Error>) -> Self {
        Self::GoTo(error)
    }
}
