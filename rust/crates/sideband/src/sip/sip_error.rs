use crate::live::LiveError;

/// Why a call to the live API failed.
#[derive(Debug, thiserror::Error)]
pub enum SipError {
    /// OpenAI answered with a status that is not a success.
    #[error("OpenAI answered {status}: {body}")]
    Api { status: u16, body: String },
    #[error("could not reach OpenAI: {0}")]
    Http(#[from] reqwest::Error),
    #[error(transparent)]
    Live(#[from] LiveError),
}
