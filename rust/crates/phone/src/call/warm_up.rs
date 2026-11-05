use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::Duration;

use tokio::sync::mpsc;
use tracing::Instrument;

use super::Call;
use super::utils::plan_line::split_plan;
use crate::assistant::Assistant;

/// The one message the backend gets as a call starts. A company's Open WebUI filter acts on it.
pub const WARM_UP_TEXT: &str = "Warm-up: the call has started.";

/// The chat variable that holds the caller's number (E.164). Open WebUI hides it from the model
/// and hands it to the model's filters.
pub const CALLER_NUMBER_KEY: &str = "caller_number";

/// How long the warm-up may take. The greeting plays for a few seconds and the caller then says
/// why they called, so a plan that comes much later helps nobody: the first question has been
/// handed over by then and the plan would be dropped. A short limit also keeps the warm-up from
/// running beside the first question for long.
const WARM_UP_WAIT: Duration = Duration::from_secs(15);

impl Call {
    /// Warms the backend up while the greeting plays: opens the call's chat and sends it the
    /// warm-up message with the caller's number as a chat variable. The reply's plan line goes to
    /// the voice; its other words are never said. A failure or a timeout is logged and changes
    /// nothing in the call.
    ///
    /// This runs on its own, outside `ask_turn`, so the caller's first question never waits for
    /// it. The two share the call's chat, which is opened once. Each names the reply it goes
    /// under, so a question never goes under a warm-up reply that is still being written.
    pub fn warm_up<A: Assistant>(self: &Arc<Self>, assistant: &Arc<A>, number: &str) {
        let (call, assistant, number) = (self.clone(), assistant.clone(), number.to_owned());
        let span = tracing::info_span!(parent: &self.span, "phone.warm_up");
        tokio::spawn(async move { call.send_warm_up(&assistant, number).await }.instrument(span));
    }

    async fn send_warm_up<A: Assistant>(self: &Arc<Self>, assistant: &Arc<A>, number: String) {
        // Not raced against the hang-up: a chat dropped half made would never be deleted.
        let chat = match self.chat_for(assistant).await {
            Ok(chat) => chat,
            Err(error) => {
                tracing::warn!(call = self.key, %error, "no warm-up: the chat could not be opened");
                return;
            }
        };
        // A chat opened after the call ended would never be deleted.
        if self.is_closed() {
            if let Some(chat) = self.chat.lock().await.take() {
                let _ = assistant.delete_chat(&chat).await;
            }
            return;
        }

        let after = self.state().last_reply.clone();
        let variables = BTreeMap::from([(CALLER_NUMBER_KEY.to_owned(), number)]);
        // The tools the warm-up starts are of no interest to the voice.
        let (progress, _) = mpsc::unbounded_channel();
        let ask = assistant.ask_with_variables(
            &chat,
            after.as_deref(),
            WARM_UP_TEXT,
            &variables,
            progress,
        );
        let reply = tokio::select! {
            reply = tokio::time::timeout(WARM_UP_WAIT, ask) => reply,
            () = self.closed() => return,
        };

        let answer = match reply {
            Ok(Ok(answer)) => answer,
            Ok(Err(error)) => {
                tracing::warn!(call = self.key, %error, "the warm-up failed");
                return;
            }
            Err(_) => {
                tracing::warn!(call = self.key, "the warm-up took too long");
                return;
            }
        };

        // Only the plan line counts. The words before it are the backend's, not the voice's.
        let plan = split_plan(&answer.text).1;
        match (self.finish_warm_up(answer.reply_id, plan.as_deref()), plan) {
            (true, Some(_)) => {
                tracing::info!(call = self.key, "the warm-up's plan is with the voice");
            }
            (true, None) => tracing::info!(call = self.key, "the warm-up came back with no plan"),
            (false, _) => tracing::info!(
                call = self.key,
                "the warm-up came after the first question; its reply and plan are dropped"
            ),
        }
    }
}
