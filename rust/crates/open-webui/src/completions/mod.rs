mod utils;

use std::collections::HashSet;
use std::time::Duration;

use reqwest::Method;
use serde_json::{Value, json};
use tokio::sync::mpsc::UnboundedSender;

use crate::chats::{Turn, append_turn, now};
use crate::models::{Answer, ChatRef, ToolStarted};
use crate::{Error, OpenWebUiClient};
use utils::answer_text::answer_text;
use utils::event::{ChatEvent, parse};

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
    /// Open WebUI runs the model and its tools itself and sends the finished answer over the
    /// socket. `progress` gets a [`ToolStarted`] the first time each tool call begins. When the
    /// socket drops or Open WebUI restarts before the answer, this is [`Error::SocketClosed`];
    /// when `wait` runs out first, [`Error::Timeout`]. One ask at a time per chat.
    pub async fn ask(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        tokio::time::timeout(wait, self.ask_and_listen(chat, model, question, progress))
            .await
            .map_err(|_| Error::Timeout)?
    }

    async fn ask_and_listen(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        progress: Option<UnboundedSender<ToolStarted>>,
    ) -> Result<Answer, Error> {
        let socket = self.client.socket().await?;
        // Listen before asking, so no event of the answer can be missed.
        let mut events = socket.subscribe(&chat.id)?;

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
        // retitle the chat to the question.
        let body = json!({
            "model": model,
            "stream": true,
            "chat_id": chat.id,
            "id": reply_id,
            "session_id": socket.sid(),
            "user_message": user_message,
            "messages": [{ "role": "user", "content": question }],
            "background_tasks": { "tags_generation": false, "follow_up_generation": false },
        });
        let url = self.client.url(&["api", "chat", "completions"]);
        self.client.send_unit(Method::POST, url, &body).await?;

        let mut started = HashSet::new();
        loop {
            let Some(payload) = events.recv().await else {
                return Err(Error::SocketClosed);
            };
            match parse(&payload, &reply_id) {
                ChatEvent::ToolStarted { item_id, name } => {
                    if let Some(progress) = &progress
                        && started.insert(item_id)
                    {
                        let _ = progress.send(ToolStarted { name });
                    }
                }
                ChatEvent::Done(done) => {
                    if let Some(error) = &done.error {
                        return Err(Error::ModelFailed(error_message(error)));
                    }
                    return answer_text(&done)
                        .map(|text| Answer { text })
                        .ok_or(Error::EmptyAnswer);
                }
                ChatEvent::Ignored => {}
            }
        }
    }
}

/// Open WebUI sends an error as text or as `{content: text}`.
fn error_message(error: &Value) -> String {
    error["content"]
        .as_str()
        .or_else(|| error.as_str())
        .map_or_else(|| error.to_string(), str::to_owned)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}
