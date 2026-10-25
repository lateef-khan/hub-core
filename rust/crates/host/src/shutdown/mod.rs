//! Stops the program on SIGTERM or SIGINT.
//!
//! In a container the program is process 1, and Linux ignores a signal that process 1 has no
//! handler for. So `docker stop` needs SIGTERM handled here, or it waits and then kills.

use std::io;

use tokio::signal::unix::{SignalKind, signal};
use tokio_util::sync::CancellationToken;

#[derive(Debug)]
pub struct Shutdown;

impl Shutdown {
    /// Cancels `token` when the first SIGTERM or SIGINT arrives. Both handlers are in place when
    /// this returns.
    pub fn on_signal(token: CancellationToken) -> io::Result<()> {
        let mut terminate = signal(SignalKind::terminate())?;
        let mut interrupt = signal(SignalKind::interrupt())?;
        tokio::spawn(async move {
            let name = tokio::select! {
                _ = terminate.recv() => "SIGTERM",
                _ = interrupt.recv() => "SIGINT",
            };
            tracing::info!(signal = name, "stopping");
            token.cancel();
        });
        Ok(())
    }
}
