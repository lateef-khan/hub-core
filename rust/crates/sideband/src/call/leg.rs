use async_trait::async_trait;

/// The real call under a session: how to end it and how to put it through to staff.
#[async_trait]
pub trait Leg: Send + Sync + 'static {
    /// Ends the call.
    async fn hang_up(&self) -> Result<(), LegError>;

    /// Starts to put the call through to `extension`. An `Ok` means the phone side took the
    /// request, not that anyone answered: the call is through when its session closes.
    async fn transfer(&self, extension: &str) -> Result<(), LegError>;
}

/// Why the phone side refused or could not be reached.
#[derive(Debug, thiserror::Error)]
#[error("{0}")]
pub struct LegError(pub String);
