//! Copies each ended GoTo call into Chatwoot as a private note in the Phone inbox.

mod call_log_catch_up;
mod call_log_copier;
mod call_log_options;
mod call_log_queue;
mod call_log_result;
mod call_log_tally;
mod utils;

use std::sync::Arc;

pub use call_log_catch_up::CallLogCatchUp;
pub use call_log_copier::CallLogCopier;
pub use call_log_options::CallLogOptions;
pub use call_log_queue::CallLogQueue;
pub use call_log_result::CallLogResult;
pub use call_log_tally::CallLogTally;

/// How many calls pass between two progress lines.
pub const PROGRESS_EVERY: usize = 500;

/// Copies each queued call, one at a time.
#[derive(Debug)]
pub struct CallLog {
    queue: Arc<CallLogQueue>,
    copier: CallLogCopier,
}

impl CallLog {
    pub fn new(queue: Arc<CallLogQueue>, copier: CallLogCopier) -> Self {
        Self { queue, copier }
    }

    /// Copies calls for as long as the program runs.
    pub async fn run(&self) {
        let mut tally = CallLogTally::default();
        loop {
            let call_id = self.queue.next().await;
            tally.add(self.copy_once(&call_id).await);
            self.log_progress(&tally);
        }
    }

    /// A failed copy is logged and the next call goes on; the next catch-up pass tries it again.
    /// Gives what the copy did, or `None` when it failed.
    async fn copy_once(&self, call_id: &str) -> Option<CallLogResult> {
        match self.copier.copy(call_id).await {
            Ok(result) => {
                // A backfill skips thousands of calls; only the ones that did something are
                // worth a line each.
                match result {
                    CallLogResult::Copied | CallLogResult::NotReady => {
                        tracing::info!("Call log {result} for call {call_id}.");
                    }
                    CallLogResult::AlreadyCopied | CallLogResult::Skipped => {
                        tracing::debug!("Call log {result} for call {call_id}.");
                    }
                }
                Some(result)
            }
            Err(error) => {
                tracing::warn!(%error, "Call log failed on call {call_id}.");
                None
            }
        }
    }

    fn log_progress(&self, tally: &CallLogTally) {
        let waiting = self.queue.waiting();
        if tally.processed().is_multiple_of(PROGRESS_EVERY) {
            tracing::info!("Call log progress: {}, {waiting} waiting.", tally.summary());
        }
        // Each call is taken off the queue before it is copied, so none waiting means the queue
        // ran dry.
        if waiting == 0 {
            tracing::info!("Call log queue empty: {}.", tally.summary());
        }
    }
}
