/// Why the live session could not be opened.
#[derive(Debug, thiserror::Error)]
pub enum LiveError {
    #[error("could not open the live session: {0}")]
    Connect(#[from] tokio_tungstenite::tungstenite::Error),
    #[error("the live session address or key is not valid: {0}")]
    Request(String),
}
