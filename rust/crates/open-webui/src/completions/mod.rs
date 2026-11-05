mod utils;

use std::collections::{BTreeMap, HashSet};
use std::time::Duration;

use reqwest::Method;
use serde::Serialize;
use tokio::sync::mpsc::UnboundedSender;

use crate::chats::{ChatMessage, Turn, append_turn, now};
use crate::models::{Answer, ChatRef, ToolStarted};
use crate::socket::ChatCompletion;
use crate::{Error, OpenWebUiClient};
use utils::answer_text::answer_text;
use utils::event::{ChatEvent, parse};

/// A pause before a new socket is opened, so a server that is restarting is not asked in a tight loop.
const RECONNECT_AFTER: Duration = Duration::from_millis(500);

/// The completion request for a reply in a saved chat.
#[derive(Serialize)]
struct CompletionRequest<'a> {
    model: &'a str,
    stream: bool,
    chat_id: &'a str,
    id: &'a str,
    session_id: &'a str,
    user_message: &'a ChatMessage,
    messages: [Question<'a>; 1],
    background_tasks: BackgroundTasks,
    /// Hidden from the model. Open WebUI saves them on the chat and hands them to the model's
    /// filters; a request without them keeps the ones saved.
    #[serde(skip_serializing_if = "BTreeMap::is_empty")]
    chat_variables: &'a BTreeMap<String, String>,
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
    /// Open WebUI runs the model and its tools itself and sends the finished answer over the
    /// socket, which is signed in as the account (see [`OpenWebUiClient::with_socket_login`]).
    /// `progress` gets a [`ToolStarted`] the first time each tool call begins. When the socket
    /// drops before the answer, the ask signs in again, listens on the new socket and reads the
    /// saved reply once, in case the answer came while it was away; Open WebUI keeps writing the
    /// reply into the chat whether or not anyone listens. When `wait` runs out first, this is
    /// [`Error::Timeout`]. One ask at a time per chat.
    pub async fn ask(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        self.ask_with_chat_variables(chat, model, question, &BTreeMap::new(), progress, wait)
            .await
    }

    /// Like [`Completions::ask`], and sets the chat's variables first. A key is lower case with
    /// digits and `_`, and starts with a letter. The model never sees them; its filters read them
    /// from `__metadata__["chat_variables"]`, in this request and in the later ones of the chat.
    pub async fn ask_with_chat_variables(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        chat_variables: &BTreeMap<String, String>,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        tokio::time::timeout(
            wait,
            self.ask_and_listen(chat, model, question, chat_variables, progress),
        )
        .await
        .map_err(|_| Error::Timeout)?
    }

    async fn ask_and_listen(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        chat_variables: &BTreeMap<String, String>,
        progress: Option<UnboundedSender<ToolStarted>>,
    ) -> Result<Answer, Error> {
        let mut socket = self.client.socket().await?;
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
        // retitle the chat to the question. The `session_id` stays: without it Open WebUI offers
        // the model none of its built-in tools and skills.
        let body = CompletionRequest {
            model,
            stream: true,
            chat_id: &chat.id,
            id: &reply_id,
            session_id: socket.sid(),
            user_message: &user_message,
            messages: [Question {
                role: "user",
                content: question,
            }],
            background_tasks: BackgroundTasks {
                tags_generation: false,
                follow_up_generation: false,
            },
            chat_variables,
        };
        let url = self.client.url(&["api", "chat", "completions"]);
        self.client
            .send_unit_traced(Method::POST, url, &body, self.client.traceparent())
            .await?;

        let mut started = HashSet::new();
        loop {
            let Some(event) = events.recv().await else {
                // The socket is gone, or this wait fell behind and was cut off, and the events
                // missed are not sent again. Listen on
                // a new one first, then read the saved reply, so nothing falls between the two.
                tokio::time::sleep(RECONNECT_AFTER).await;
                socket = self.client.socket().await?;
                events = socket.subscribe(&chat.id)?;
                if let Some(done) = self.saved_reply(&chat.id, &reply_id).await? {
                    return finish(&done);
                }
                continue;
            };
            match parse(event, &reply_id) {
                ChatEvent::ToolStarted { item_id, name } => {
                    if let Some(progress) = &progress
                        && started.insert(item_id)
                    {
                        let _ = progress.send(ToolStarted { name });
                    }
                }
                ChatEvent::Done(done) => return finish(&done),
                ChatEvent::Ignored => {}
            }
        }
    }

    /// The reply, when the saved chat has it finished.
    async fn saved_reply(
        &self,
        chat_id: &str,
        reply_id: &str,
    ) -> Result<Option<ChatCompletion>, Error> {
        let saved = self.client.chats().load(chat_id).await?;
        Ok(saved
            .history
            .messages
            .get(reply_id)
            .map(ChatCompletion::of)
            .filter(ChatCompletion::is_done))
    }
}

fn finish(done: &ChatCompletion) -> Result<Answer, Error> {
    if let Some(error) = &done.error {
        return Err(Error::ModelFailed(error.message()));
    }
    answer_text(done)
        .map(|text| Answer { text })
        .ok_or(Error::EmptyAnswer)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}
