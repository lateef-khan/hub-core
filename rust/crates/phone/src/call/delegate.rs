use std::any::Any;
use std::panic::AssertUnwindSafe;
use std::sync::Arc;
use std::time::Duration;

use futures_util::FutureExt;
use open_webui::Error;
use open_webui::models::{ChatRef, ToolStarted};
use tokio::sync::mpsc;
use tokio::time::Instant;
use tracing::{Instrument, Span, field};

use super::Call;
use super::utils::pieces::pieces;
use super::utils::plan_line::split_plan;
use super::utils::tool_rounds::tool_rounds;
use crate::assistant::Assistant;
use crate::live::AppendKind;

const COULD_NOT_ANSWER: &str =
    "The backend could not answer. Say sorry, and ask the caller to try again.";

impl Call {
    /// Asks the model what the caller said and reads the answer through the voice. With no
    /// delegation (the program asked on its own) the answer is plain commentary and no
    /// progress is told. Gives the id of the last append, which the voice acknowledges when
    /// it has read it.
    ///
    /// The turn is one span, a child of the call's: the wait, the tools and rounds the model
    /// used, and how it ended. The request to Open WebUI carries the span, so Open WebUI's own
    /// trace of the turn joins it.
    pub(crate) async fn delegate<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        delegation: Option<String>,
        words: String,
    ) -> Option<String> {
        let span = tracing::info_span!(
            parent: &self.span,
            "phone.turn",
            delegation = delegation.as_deref().unwrap_or_default(),
            wait_ms = field::Empty,
            tools = field::Empty,
            rounds = field::Empty,
            outcome = field::Empty,
        );

        self.turn(assistant, delegation, words)
            .instrument(span)
            .await
    }

    async fn turn<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        delegation: Option<String>,
        words: String,
    ) -> Option<String> {
        let began = Instant::now();
        let turn = Span::current();
        let (progress, mut tools) = mpsc::unbounded_channel::<ToolStarted>();
        let teller = {
            let (call, delegation) = (self.clone(), delegation.clone());
            tokio::spawn(
                async move {
                    let mut starts = Vec::new();
                    while let Some(tool) = tools.recv().await {
                        starts.push(began.elapsed());
                        tracing::info!(
                            call = call.key,
                            tool = tool.name,
                            "the backend started a tool"
                        );
                        if let Some(id) = &delegation {
                            call.out.append(
                                AppendKind::Thinking,
                                Some(id),
                                &format!(
                                    "The backend is running the tool {}. No answer yet.",
                                    tool.name
                                ),
                            );
                        }
                    }
                    starts
                }
                .instrument(turn.clone()),
            )
        };

        // A caller who hangs up has no use for the answer. A panic in the ask is a failed ask, so
        // the caller still hears sorry or is put through, and the ask is closed.
        let asking = AssertUnwindSafe(self.ask_through_failures(
            assistant,
            &words,
            progress,
            delegation.as_deref(),
        ))
        .catch_unwind();
        let answer = tokio::select! {
            answer = asking => Some(answer.unwrap_or_else(|panic| Err(self.ask_panicked(&*panic)))),
            () = self.closed() => None,
        };
        // The ask has let go of its end of the channel; the teller tells what is left and stops.
        let starts = teller.await.unwrap_or_default();
        turn.record("wait_ms", millis(began.elapsed()));
        turn.record("tools", starts.len() as u64);
        let Some(answer) = answer else {
            turn.record("outcome", "caller_left");
            self.close_ask();
            return None;
        };

        let text = match answer {
            Ok(text) => {
                // One more round than the rounds that asked for tools: the one that writes the
                // answer.
                turn.record("rounds", tool_rounds(&starts) as u64 + 1);
                turn.record("outcome", "answered");
                text
            }
            Err(error) => {
                tracing::warn!(call = self.key, %error, "the backend could not answer");
                turn.record(
                    "outcome",
                    if matches!(error, Error::Timeout) {
                        "timed_out"
                    } else {
                        "failed"
                    },
                );
                match self.hand_to_a_person(&error, &words).await {
                    Some(told) => told.to_owned(),
                    None => COULD_NOT_ANSWER.to_owned(),
                }
            }
        };
        // The model ends its reply with a plan line for the voice. The voice never reads it out;
        // it is held and sent right after the answer, as a plan from the plan tool is.
        let (reply, plan) = split_plan(&text);
        if let Some(plan) = plan {
            self.plan(&plan);
        }
        let mut last = None;
        for piece in pieces(&reply) {
            last = Some(
                self.out
                    .append(AppendKind::Commentary, delegation.as_deref(), &piece),
            );
        }
        // A plan held while the backend worked goes right after the answer.
        self.close_ask();
        self.finish_ending(last.clone()).await;
        last
    }

    /// Logs a panic in the ask and gives the error the failed ask goes on with.
    fn ask_panicked(&self, panic: &(dyn Any + Send)) -> Error {
        let message = panic
            .downcast_ref::<&str>()
            .copied()
            .or_else(|| panic.downcast_ref::<String>().map(String::as_str))
            .unwrap_or("no message");
        tracing::error!(call = self.key, message, "the ask to the backend panicked");
        Error::Middleware(format!("the ask panicked: {message}"))
    }

    /// One ask to the usual agent, or to the fallback agent `agent`.
    pub(super) async fn ask<A: Assistant>(
        &self,
        assistant: &Arc<A>,
        agent: Option<&str>,
        words: &str,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<String, Error> {
        let _turn = self.ask_turn.lock().await;
        let chat = self.chat_for(assistant).await?;
        let after = {
            let mut state = self.state();
            state.asked_backend = true;
            state.last_reply.clone()
        };

        let answer = match agent {
            Some(agent) => {
                assistant
                    .ask_as(agent, &chat, after.as_deref(), words, progress)
                    .await?
            }
            None => {
                assistant
                    .ask(&chat, after.as_deref(), words, progress)
                    .await?
            }
        };
        self.state().last_reply = Some(answer.reply_id);
        Ok(answer.text)
    }

    /// The call's chat, opened by whoever needs it first: the warm-up or the first question.
    /// The lock is held while it is opened, so the other finds it and no second chat is made.
    pub(super) async fn chat_for<A: Assistant>(
        &self,
        assistant: &Arc<A>,
    ) -> Result<ChatRef, Error> {
        let mut chat = self.chat.lock().await;
        match &*chat {
            Some(chat) => Ok(chat.clone()),
            None => Ok(chat.insert(assistant.open_chat(&self.title).await?).clone()),
        }
    }
}

fn millis(length: Duration) -> u64 {
    u64::try_from(length.as_millis()).unwrap_or(u64::MAX)
}
