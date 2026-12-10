/// Why an ask got no answer.
#[derive(Debug, thiserror::Error)]
pub enum AssistantError {
    #[error(transparent)]
    OpenWebUi(#[from] open_webui::Error),
    #[error(transparent)]
    Agno(#[from] agno::Error),
    /// The ask panicked.
    #[error("the ask panicked: {0}")]
    Panicked(String),
    /// No answer within the time the program gave it.
    #[error("no answer within the wait")]
    Timeout,
    /// The Agno session is not one this program opened, or it was closed.
    #[error("no such Agno session")]
    NoSession,
}

impl AssistantError {
    /// Whether the answer did not come in time, from whichever side gave up.
    pub fn is_timeout(&self) -> bool {
        matches!(
            self,
            Self::Timeout
                | Self::OpenWebUi(open_webui::Error::Timeout)
                | Self::Agno(agno::Error::Timeout)
        )
    }
}
