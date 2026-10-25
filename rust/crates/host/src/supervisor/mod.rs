//! Runs a feature's jobs, and runs one again when it ends.

use std::time::Duration;

use retry_policies::Jitter;
use tokio::task::JoinHandle;
use tokio::time::{Instant, sleep};
use tracing::Instrument;

use crate::utils::backoff::Backoff;
use crate::utils::panic_message::panic_message;
use crate::{Health, HostContext, Job, JobKind, JobStatus};

/// A job that ran this long without ending was healthy, so a later failure starts the waits
/// again from one second.
const HEALTHY_AFTER: Duration = Duration::from_secs(600);

#[derive(Debug, Clone)]
pub(crate) struct Supervisor {
    feature: &'static str,
    ctx: HostContext,
    health: Health,
}

impl Supervisor {
    pub(crate) fn new(feature: &'static str, ctx: HostContext, health: Health) -> Self {
        Self {
            feature,
            ctx,
            health,
        }
    }

    pub(crate) fn spawn(&self, job: Job) -> JoinHandle<()> {
        let supervisor = self.clone();
        tokio::spawn(async move { supervisor.supervise(job).await })
    }

    /// A new copy of the job starts only after the old one has ended, so there are never two.
    /// Every job is safe to cut at any tick, so a stop aborts it.
    async fn supervise(&self, job: Job) {
        let key = format!("{}.{}", self.feature, job.name());
        let backoff = Backoff::new(Jitter::Bounded);
        let mut restarts = 0u32;
        let mut failures_in_a_row = 0u32;
        loop {
            self.health.set_job(&key, JobStatus::running(restarts));
            let span = tracing::info_span!("job", feature = self.feature, name = job.name());
            let started = Instant::now();
            let mut task = tokio::spawn(job.start().instrument(span));
            let ended = tokio::select! {
                () = self.ctx.shutdown.cancelled() => {
                    task.abort();
                    return;
                }
                ended = &mut task => ended,
            };

            let last_panic = match ended {
                Ok(()) if job.kind() == JobKind::Once => {
                    self.health.set_job(&key, JobStatus::done(restarts));
                    return;
                }
                Ok(()) => {
                    tracing::error!(
                        feature = self.feature,
                        job = job.name(),
                        "a job that should never end has ended"
                    );
                    None
                }
                Err(error) if error.is_panic() => {
                    let message = panic_message(error.into_panic());
                    tracing::error!(feature = self.feature, job = job.name(), %message, "a job panicked");
                    Some(message)
                }
                // Cut by something other than this supervisor, which the runtime does only as it
                // shuts down.
                Err(_) => return,
            };

            if started.elapsed() >= HEALTHY_AFTER {
                failures_in_a_row = 0;
            }
            let wait = backoff.wait(failures_in_a_row);
            failures_in_a_row += 1;
            restarts += 1;
            self.health
                .set_job(&key, JobStatus::restarting(restarts, last_panic));
            tokio::select! {
                () = self.ctx.shutdown.cancelled() => return,
                () = sleep(wait) => {}
            }
        }
    }
}
