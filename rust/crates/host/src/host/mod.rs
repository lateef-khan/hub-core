//! Starts the features and keeps the board of what each one is doing.

use std::future::Future;

use retry_policies::Jitter;
use tokio::time::sleep;
use tracing::Instrument;

use crate::supervisor::Supervisor;
use crate::utils::backoff::Backoff;
use crate::utils::panic_message::panic_message;
use crate::{ChatRules, FeatureSlot, FeatureStatus, Health, HostContext, Job, Mount, StartError};

#[derive(Debug, Clone)]
pub struct Host {
    ctx: HostContext,
    health: Health,
    chat_rules: ChatRules,
}

impl Host {
    pub fn new(ctx: HostContext) -> Self {
        Self {
            ctx,
            health: Health::default(),
            chat_rules: ChatRules::default(),
        }
    }

    pub fn health(&self) -> Health {
        self.health.clone()
    }

    /// The rules of the features that have started.
    pub fn chat_rules(&self) -> ChatRules {
        self.chat_rules.clone()
    }

    /// Records a feature the operator kept off, so `/health` names it.
    pub fn disable(&self, feature: &str, reason: &str) {
        tracing::info!(feature, reason, "feature is kept off");
        self.health
            .set_feature(feature, FeatureStatus::disabled(reason.to_owned()));
    }

    /// Runs a job of the program itself, not of a feature, under the same supervision.
    pub fn run_job(&self, owner: &'static str, job: Job) {
        Supervisor::new(owner, self.ctx.clone(), self.health.clone()).spawn(job);
    }

    /// Starts a feature in the background. `start` runs again, after a wait that grows, as long
    /// as it fails. When it gives a [`Mount`], the routers go into the slots and the jobs run.
    /// A [`StartError::Off`] is final.
    pub fn start<F, Fut>(
        &self,
        feature: &'static str,
        public: Option<FeatureSlot>,
        private: Option<FeatureSlot>,
        start: F,
    ) where
        F: Fn() -> Fut + Send + 'static,
        Fut: Future<Output = Result<Mount, StartError>> + Send + 'static,
    {
        self.health.set_feature(feature, FeatureStatus::starting());
        let host = self.clone();
        let span = tracing::info_span!("feature", name = feature);
        tokio::spawn(
            async move {
                if let Some(mount) = host.start_until_it_works(feature, start).await {
                    host.mount(feature, public, private, mount);
                }
            }
            .instrument(span),
        );
    }

    /// `None` when the feature is off or the program is stopping.
    async fn start_until_it_works<F, Fut>(&self, feature: &'static str, start: F) -> Option<Mount>
    where
        F: Fn() -> Fut + Send + 'static,
        Fut: Future<Output = Result<Mount, StartError>> + Send + 'static,
    {
        let backoff = Backoff::new(Jitter::Bounded);
        let mut tries = 0u32;
        loop {
            // Its own task, so a panic in the start is a failed start and not a lost feature.
            let attempt = tokio::spawn(start());
            let outcome = tokio::select! {
                () = self.ctx.shutdown.cancelled() => return None,
                outcome = attempt => outcome,
            };
            let error = match outcome {
                Ok(Ok(mount)) => return Some(mount),
                Ok(Err(StartError::Off(reason))) => {
                    tracing::warn!(feature, %reason, "feature is off");
                    self.health.set_feature(feature, FeatureStatus::off(reason));
                    return None;
                }
                Ok(Err(StartError::Failed(error))) => error.to_string(),
                Err(error) if error.is_panic() => {
                    format!("the start panicked: {}", panic_message(error.into_panic()))
                }
                Err(_) => return None,
            };
            let wait = backoff.wait(tries);
            tries += 1;
            tracing::error!(feature, tries, %error, "feature could not start, trying again");
            self.health.set_feature(
                feature,
                FeatureStatus::start_failed(error, tries, wait.as_secs()),
            );
            tokio::select! {
                () = self.ctx.shutdown.cancelled() => return None,
                () = sleep(wait) => {}
            }
        }
    }

    fn mount(
        &self,
        feature: &'static str,
        public: Option<FeatureSlot>,
        private: Option<FeatureSlot>,
        mount: Mount,
    ) {
        place(feature, "public", public, mount.public);
        place(feature, "private", private, mount.private);
        self.chat_rules.add(mount.chat_rules);
        let supervisor = Supervisor::new(feature, self.ctx.clone(), self.health.clone());
        for job in mount.jobs {
            supervisor.spawn(job);
        }
        self.health.set_feature(feature, FeatureStatus::running());
        tracing::info!(feature, "feature is running");
    }
}

fn place(feature: &str, side: &str, slot: Option<FeatureSlot>, router: Option<axum::Router>) {
    match (slot, router) {
        (Some(slot), Some(router)) => slot.set(router),
        (None, Some(_)) => {
            tracing::error!(
                feature,
                side,
                "the feature has routes but no place for them"
            );
        }
        (_, None) => {}
    }
}
