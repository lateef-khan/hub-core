//! What a turn does when the model fails: ask it once more, ask the fallback agents in order, and
//! at the end put the caller through to a person, so a failing model does not leave a caller with
//! an apology and nobody to talk to.

use std::sync::Arc;
use std::time::Duration;

use open_webui::Error;
use open_webui::models::ToolStarted;
use tokio::sync::mpsc::UnboundedSender;
use tokio::time::Instant;

use super::utils::worth_retrying::{worth_retrying, worth_retrying_the_same_model};
use super::{ALREADY_ENDING, Call};
use crate::assistant::Assistant;
use crate::live::AppendKind;

/// The wait before the same model is asked again. It skips a short blip (a restart, a 5xx) and
/// costs the caller little.
const PAUSE_BEFORE_RETRY: Duration = Duration::from_secs(2);

/// All of the fallback agents together get this long. With the first wait that is the most a
/// question takes.
const FALLBACK_BUDGET: Duration = Duration::from_secs(30);

/// A failure that comes later than this counts as a timeout: the same model is not asked again.
const FAST_FAILURE: Duration = Duration::from_secs(10);

const ONE_MOMENT: &str = "The backend is slow. Tell the caller in one short sentence that you need a moment more. Do not ask them to repeat.";
pub(super) const PUTTING_THROUGH: &str = "The backend cannot answer right now. Tell the caller in one short sentence that you are putting them through to a person on our team now.";

impl Call {
    /// Asks the model what the caller said. After a fast failure worth another try, the same model
    /// is asked once more (not after a timeout or a late failure), then each fallback agent in order within a shared
    /// time budget. A call that is ending is not asked again: the model may have run `end_call`
    /// or a transfer before it failed. Gives the last error when every ask failed.
    pub(super) async fn ask_through_failures<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        words: &str,
        progress: UnboundedSender<ToolStarted>,
        delegation: Option<&str>,
    ) -> Result<String, Error> {
        let asked_at = Instant::now();
        let mut error = match self.ask(assistant, None, words, progress.clone()).await {
            Ok(text) => return Ok(text),
            Err(error) => error,
        };
        let failed_fast = asked_at.elapsed() < FAST_FAILURE;
        let mut held = false;

        if failed_fast && self.may_try_again(&error) && worth_retrying_the_same_model(&error) {
            tracing::warn!(call = self.key, %error, "the backend failed; the same model is asked again");
            self.hold(delegation, ONE_MOMENT);
            held = true;
            tokio::time::sleep(PAUSE_BEFORE_RETRY).await;

            match self.ask(assistant, None, words, progress.clone()).await {
                Ok(text) => return Ok(text),
                Err(again) => error = again,
            }
        }

        let fallbacks = assistant.fallback_agents();
        if fallbacks.is_empty() || !self.may_try_again(&error) {
            return Err(error);
        }
        if !held {
            self.hold(delegation, ONE_MOMENT);
        }

        let deadline = Instant::now() + FALLBACK_BUDGET;
        for agent in fallbacks {
            if Instant::now() >= deadline || self.is_ending() || self.is_closed() {
                break;
            }
            tracing::warn!(call = self.key, %error, agent, "the backend failed; a fallback agent is asked");

            let asking = self.ask(assistant, Some(&agent), words, progress.clone());
            match tokio::time::timeout_at(deadline, asking).await {
                Ok(Ok(text)) => return Ok(text),
                Ok(Err(failed)) => error = failed,
                Err(_) => error = Error::Timeout,
            }
        }

        tracing::warn!(call = self.key, %error, "every ask failed");
        Err(error)
    }

    /// Puts the caller through to a person after every ask failed, when a transfer line is set
    /// and the office is not known to be closed. The note for staff says why and what the caller
    /// said. Gives what the voice is told, or None when nobody is put through.
    pub(super) async fn hand_to_a_person(
        &self,
        error: &Error,
        words: &str,
    ) -> Option<&'static str> {
        if self.is_ending() {
            return None;
        }
        let line = self.failure_transfer.get()?;
        if self.office.is_open().await == Some(false) {
            tracing::info!(
                call = self.key,
                "no transfer after the failure: the office is closed"
            );
            return None;
        }

        let summary = format!(
            "The AI could not answer ({error}). The caller's words: {}",
            words.trim()
        );
        if self.request_transfer(line, &summary).await == ALREADY_ENDING {
            return None;
        }

        Some(PUTTING_THROUGH)
    }

    /// A failure is asked again only when it is worth it and the call is not ending.
    fn may_try_again(&self, error: &Error) -> bool {
        worth_retrying(error) && !self.is_ending() && !self.is_closed()
    }

    /// Tells the voice to say a short line to the caller while the program tries again.
    fn hold(&self, delegation: Option<&str>, line: &str) {
        self.out.append(AppendKind::Commentary, delegation, line);
    }
}
