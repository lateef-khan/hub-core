mod utils;

use std::collections::{BTreeMap, HashSet};
use std::time::Duration;

use reqwest::Method;
use serde::Serialize;
use tokio::sync::mpsc::UnboundedSender;

use crate::chats::{ChatMessage, Turn, append_turn, now};
use crate::models::{Answer, AskOptions, ChatRef, ToolStarted};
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
    #[serde(skip_serializing_if = "Option::is_none")]
    chat_variables: Option<&'a BTreeMap<String, String>>,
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
    /// reply into the chat whether or not anyone listens. A `chat:message:error` event ends the
    /// ask at once as [`Error::ModelFailed`]. When `wait` runs out first, the saved reply is read
    /// once more: its error is [`Error::ModelFailed`], and with none this is [`Error::Timeout`]. The question goes under the chat's current message, so this is one ask
    /// at a time per chat; [`Completions::ask_with`] can place it elsewhere.
    pub async fn ask(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        self.ask_with(chat, model, question, AskOptions::default(), progress, wait)
            .await
    }

    /// Like [`Completions::ask`], with the question under `options.parent` and the chat's
    /// variables set first. Two asks can run in one chat when each names its own parent.
    pub async fn ask_with(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        options: AskOptions<'_>,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        let reply_id = new_id();

        let listening = self.ask_and_listen(chat, model, question, options, progress, &reply_id);

        match tokio::time::timeout(wait, listening).await {
            Ok(answered) => answered,
            // The error event may have been missed; Open WebUI saves the error in the reply too,
            // so the log can name the real reason. A chat that cannot be read leaves the timeout.
            Err(_) => match self.saved_reply(&chat.id, &reply_id).await {
                Ok(Some(ChatCompletion {
                    error: Some(error), ..
                })) => Err(Error::ModelFailed(error.message())),
                _ => Err(Error::Timeout),
            },
        }
    }

    async fn ask_and_listen(
        &self,
        chat: &ChatRef,
        model: &str,
        question: &str,
        options: AskOptions<'_>,
        progress: Option<UnboundedSender<ToolStarted>>,
        reply_id: &str,
    ) -> Result<Answer, Error> {
        let mut socket = self.client.socket().await?;
        // Listen before asking, so no event of the answer can be missed.
        let mut events = socket.subscribe(&chat.id)?;

        let user_id = new_id();
        let chats = self.client.chats();
        let mut saved = chats.load(&chat.id).await?;
        let user_message = append_turn(
            &mut saved,
            &Turn {
                parent: options.parent,
                model,
                question,
                user_id: &user_id,
                reply_id,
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
            id: reply_id,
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
            chat_variables: options
                .chat_variables
                .filter(|variables| !variables.is_empty()),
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
                if let Some(done) = self.saved_reply(&chat.id, reply_id).await? {
                    return finish(&done, reply_id);
                }
                continue;
            };
            match parse(event, reply_id) {
                ChatEvent::ToolStarted { item_id, name } => {
                    if let Some(progress) = &progress
                        && started.insert(item_id)
                    {
                        let _ = progress.send(ToolStarted { name });
                    }
                }
                ChatEvent::Done(done) => return finish(&done, reply_id),
                ChatEvent::Failed(reason) => return Err(Error::ModelFailed(reason)),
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

fn finish(done: &ChatCompletion, reply_id: &str) -> Result<Answer, Error> {
    if let Some(error) = &done.error {
        return Err(Error::ModelFailed(error.message()));
    }
    answer_text(done)
        .map(|text| Answer {
            text,
            reply_id: reply_id.to_owned(),
        })
        .ok_or(Error::EmptyAnswer)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}
