mod content_part;
mod model_error;
mod output_item;
mod raw_text;
mod reply;
mod tool_output;
mod tool_output_part;
mod utils;

use std::time::Duration;

use reqwest::Method;
use serde::Serialize;

use crate::chats::{ChatMessage, Turn, append_turn, now};
use crate::models::{Answer, ChatRef};
use crate::{Error, OpenWebUiClient};
use utils::answer_text::answer_text;

pub(crate) use content_part::ContentPart;
pub(crate) use model_error::ModelError;
pub(crate) use output_item::OutputItem;
pub(crate) use raw_text::RawText;
pub(crate) use reply::Reply;
pub(crate) use tool_output::ToolOutput;
pub(crate) use tool_output_part::ToolOutputPart;

/// How often the saved reply is read again when the request came back before the model was done.
const READ_EVERY: Duration = Duration::from_millis(500);

/// The completion request for a reply in a saved chat.
#[derive(Serialize)]
struct CompletionRequest<'a> {
    model: &'a str,
    stream: bool,
    chat_id: &'a str,
    id: &'a str,
    user_message: &'a ChatMessage,
    messages: [Question<'a>; 1],
    background_tasks: BackgroundTasks,
}

#[derive(Serialize)]
struct Question<'a> {
    role: &'static str,
    content: &'a str,
}

#[derive(Serialize)]
struct BackgroundTasks {
    tags_generation: bool,
    follow_up_generation: bool,
}

/// Model completions in a saved chat.
#[derive(Debug, Clone, Copy)]
pub struct Completions<'a> {
    client: &'a OpenWebUiClient,
}

impl<'a> Completions<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// Asks `model` the `question` in the saved `chat` and waits for the answer.
    ///
    /// The request names no socket session, so Open WebUI answers it only when the model and its
    /// tools are done, and saves the reply into the chat itself. The answer is read from that
    /// saved reply, so no live socket is needed and an API key is enough. The chat is the
    /// conversation's memory: the question and the reply stay in it, and the next ask carries the
    /// whole history. When `wait` runs out first, this is [`Error::Timeout`]. One ask at a time
    /// per chat.
    pub async fn ask(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        wait: Duration,
    ) -> Result<Answer, Error> {
        tokio::time::timeout(wait, self.ask_and_read(chat, model, question, wait))
            .await
            .map_err(|_| Error::Timeout)?
    }

    async fn ask_and_read(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        wait: Duration,
    ) -> Result<Answer, Error> {
        let user_id = new_id();
        let reply_id = new_id();
        let chats = self.client.chats();
        let mut saved = chats.load(&chat.id).await?;
        let user_message = append_turn(
            &mut saved,
            &Turn {
                model,
                question,
                user_id: &user_id,
                reply_id: &reply_id,
                at: now(),
            },
        )?;
        chats.save(&chat.id, &saved).await?;

        // Open WebUI replaces `messages` with the chat's own history, tool results included,
        // because the request names a saved chat and a user message. There is no
        // `title_generation` key at all: with it present, even as false, the first turn would
        // retitle the chat to the question. There is no `session_id` either: with one, Open WebUI
        // answers at once and sends the reply to the user's socket room, which an API key never
        // joins.
        let body = CompletionRequest {
            model,
            stream: true,
            chat_id: &chat.id,
            id: &reply_id,
            user_message: &user_message,
            messages: [Question {
                role: "user",
                content: question,
            }],
            background_tasks: BackgroundTasks {
                tags_generation: false,
                follow_up_generation: false,
            },
        };
        let url = self.client.url(&["api", "chat", "completions"]);
        // The request lasts as long as the model and its tools do, so the client's usual limit
        // does not apply; `ask` ends it by its own wait.
        self.client
            .send_unit_within(Method::POST, url, &body, wait + READ_EVERY)
            .await?;

        loop {
            let saved = chats.load(&chat.id).await?;
            let reply = saved
                .history
                .messages
                .get(&reply_id)
                .ok_or_else(|| Error::Unexpected("the chat lost the reply".into()))?;
            let reply = Reply::of(reply);
            if reply.is_done() {
                if let Some(error) = &reply.error {
                    return Err(Error::ModelFailed(error.message()));
                }
                return answer_text(&reply)
                    .map(|text| Answer { text })
                    .ok_or(Error::EmptyAnswer);
            }
            tokio::time::sleep(READ_EVERY).await;
        }
    }
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}
