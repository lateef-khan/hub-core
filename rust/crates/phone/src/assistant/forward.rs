use tokio::sync::mpsc::{self, UnboundedSender};

use super::ToolStarted;

/// A sender for an SDK's tool starts that passes each one on to `progress`, named by `name_of`.
/// It lets go of `progress` once the SDK lets go of the sender, so the listener sees the end of
/// the ask as it would with the SDK's own sender.
pub(super) fn forward<T: Send + 'static>(
    progress: UnboundedSender<ToolStarted>,
    name_of: fn(T) -> String,
) -> UnboundedSender<T> {
    let (sender, mut started) = mpsc::unbounded_channel::<T>();
    tokio::spawn(async move {
        while let Some(tool) = started.recv().await {
            let _ = progress.send(ToolStarted {
                name: name_of(tool),
            });
        }
    });
    sender
}
