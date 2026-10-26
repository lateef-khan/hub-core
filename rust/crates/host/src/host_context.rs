use tokio_util::sync::CancellationToken;
use tokio_util::task::TaskTracker;

/// What the host gives every feature when it starts.
#[derive(Debug, Clone, Default)]
pub struct HostContext {
    /// Cancelled when the program is told to stop.
    pub shutdown: CancellationToken,
    /// Work that a request starts and that must be allowed to finish at a stop, such as a phone
    /// call. Spawn it here, not with a bare `tokio::spawn`.
    pub tracker: TaskTracker,
}
