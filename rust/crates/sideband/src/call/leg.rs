use async_trait::async_trait;

/// The real call under a session: how to end it.
#[async_trait]
pub trait Leg: Send + Sync + 'static {
    /// Ends the call.
    async fn hang_up(&self) -> Result<(), LegError>;
}

/// Why the phone side refused or could not be reached.
#[derive(Debug, thiserror::Error)]
#[error("{0}")]
pub struct LegError(pub String);
