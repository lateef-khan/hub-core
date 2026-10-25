/// Why one step of the program failed.
#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    GoTo(#[from] goto::Error),
    /// Chatwoot answered, but left out an id the next step needs.
    #[error("{0}")]
    Incomplete(&'static str),
}
