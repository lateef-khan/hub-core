use async_trait::async_trait;

use super::LegError;

/// The real call under a session: how to end it and how to put it through to staff.
#[async_trait]
pub trait Leg: Send + Sync + 'static {
    /// Ends the call.
    async fn hang_up(&self) -> Result<(), LegError>;

    /// Starts to put the call through to `extension`. An `Ok` means the phone side took the
    /// request, not that anyone answered: the call is through when its session closes.
    async fn transfer(&self, extension: &str) -> Result<(), LegError>;

    /// Whether the session closes by itself once the phone side took a transfer. When it does
    /// not, the hub's part ends at the `Ok` and the program hangs up the session.
    fn ends_on_transfer(&self) -> bool;
}
