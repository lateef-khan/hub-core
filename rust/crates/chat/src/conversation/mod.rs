//! A visitor's message in, the model's answer out: one ask at a time per conversation, in the
//! order the messages arrived.

mod ask_error;
mod job;
mod utils;

use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::Instant;

use chatwoot::models::{ConversationStatus, MessageType, NewMessage};

use crate::app::App;
use crate::assistant::Assistant;

pub(crate) use ask_error::AskError;
pub(crate) use job::Job;
pub(crate) use utils::queues::Queues;
use utils::seed::seed_from;

/// A chat's title is this and the Chatwoot conversation id. The program finds its chats again
/// by title and keeps no list of them.
pub(crate) const TITLE_PREFIX: &str = "chatwoot:";

const SORRY: &str = "Sorry, something went wrong on our side. Please try again.";

impl<A: Assistant> App<A> {
    /// Puts the job last in its conversation's line, and starts the line's worker if it has none.
    pub(crate) fn enqueue(self: &Arc<Self>, job: Job) {
        let conversation = job.conversation;
        let start = self
            .queues
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .push(conversation, job);
        if start {
            self.tracker.spawn(self.clone().work(conversation));
        }
    }

    /// Answers the conversation's jobs one by one until none is left.
    async fn work(self: Arc<Self>, conversation: u64) {
        loop {
            let next = self
                .queues
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner)
                .next(conversation);
            let Some(job) = next else { break };
            // Run on its own task, so a panic in one answer cannot leave the line without a worker.
            let app = self.clone();
            if self
                .tracker
                .spawn(async move { app.answer(job).await })
                .await
                .is_err()
            {
                tracing::error!(conversation, "answering panicked");
            }
        }
    }

    /// Asks the model and posts what it says. When anything fails the visitor gets the fixed
    /// apology, never silence.
    ///
    /// The status is read again first: an earlier answer in the line may have handed the
    /// conversation to staff, and then the bot must stay quiet.
    async fn answer(&self, job: Job) {
        match self.bot.conversations().get(job.conversation).await {
            Ok(conversation) if conversation.status != ConversationStatus::Pending => {
                tracing::info!(
                    conversation = job.conversation,
                    "a person has the conversation now"
                );
                return;
            }
            Ok(_) => {}
            Err(error) => {
                tracing::warn!(conversation = job.conversation, %error, "could not read the status");
            }
        }
        let started = Instant::now();
        self.show_typing(job.conversation, true).await;

        let text = match self.ask(&job).await {
            Ok(text) => {
                tracing::info!(
                    conversation = job.conversation,
                    seconds = format!("{:.1}", started.elapsed().as_secs_f32()),
                    "answered"
                );
                text
            }
            Err(error) => {
                tracing::error!(conversation = job.conversation, %error, "could not answer");
                SORRY.to_owned()
            }
        };
        let reply = NewMessage {
            content: text,
            message_type: MessageType::Outgoing,
            private: false,
            source_id: None,
            content_attributes: BTreeMap::new(),
        };
        if let Err(error) = self.bot.messages().create(job.conversation, &reply).await {
            tracing::error!(conversation = job.conversation, %error, "could not post the answer");
        }
        self.show_typing(job.conversation, false).await;
    }

    async fn ask(&self, job: &Job) -> Result<String, AskError> {
        let title = format!("{TITLE_PREFIX}{}", job.conversation);
        let chat = match self.assistant.find_chat(&title).await? {
            Some(chat) => chat,
            None => {
                // A visitor who comes back after the sweep deleted the chat starts a new one
                // that knows what was said before.
                let earlier = self
                    .staff
                    .conversations()
                    .messages(job.conversation, Some(job.message))
                    .await?;
                self.assistant
                    .create_chat(&title, seed_from(&earlier))
                    .await?
            }
        };
        Ok(self
            .assistant
            .ask(&chat, &job.model, &job.question)
            .await?
            .text)
    }

    /// The typing dots are a courtesy: a failure is not worth failing the answer for.
    async fn show_typing(&self, conversation: u64, on: bool) {
        if let Err(error) = self
            .bot
            .conversations()
            .toggle_typing(conversation, on)
            .await
        {
            tracing::debug!(conversation, %error, "could not toggle the typing dots");
        }
    }
}
